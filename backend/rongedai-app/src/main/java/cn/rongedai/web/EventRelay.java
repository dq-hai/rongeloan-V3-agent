package cn.rongedai.web;

import com.rabbitmq.client.*;
import jakarta.annotation.PreDestroy;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Component;
import org.springframework.transaction.support.TransactionTemplate;

@Component
@Profile("db | prod")
class EventRelay {
    static final String QUEUE="rong.operation.v1";
    private final BusinessStore store;
    private final TransactionTemplate tx;
    private final ScheduledExecutorService worker=Executors.newSingleThreadScheduledExecutor();
    private final ConnectionFactory factory=new ConnectionFactory();
    private Connection connection;
    private Channel channel;
    private int failures;
    EventRelay(BusinessStore store,TransactionTemplate tx,@Value("${RONG_AMQP_URL:}") String url) throws Exception {
        this.store=store;
        this.tx=tx;
        if(url.isBlank())return;
        factory.setUri(url);
        factory.setConnectionTimeout(2000);
        factory.setHandshakeTimeout(4000);
        factory.setAutomaticRecoveryEnabled(false);
        worker.schedule(this::tick,1,TimeUnit.SECONDS);
    }
    private void connect() throws Exception {
        if(channel!=null && channel.isOpen())return;
        disconnect();
        connection=factory.newConnection();
        channel=connection.createChannel();
        channel.queueDeclare(QUEUE,true,false,false,null);
        channel.confirmSelect();
    }
    private void tick(){
        try {
            var db=store.db;
            var ids=db.queryForList("SELECT id FROM delivery_outbox WHERE sent_at IS NULL ORDER BY created_at LIMIT 50",String.class);
            for(String id:ids){
                db.update("UPDATE delivery_outbox SET attempts=attempts+1 WHERE id=? AND sent_at IS NULL",id);
                connect();
                channel.basicPublish("",QUEUE,MessageProperties.PERSISTENT_TEXT_PLAIN,id.getBytes(StandardCharsets.US_ASCII));
                channel.waitForConfirmsOrDie(4000);
                db.update("UPDATE delivery_outbox SET sent_at=UTC_TIMESTAMP(3) WHERE id=?",id);
            }
            connect();
            for(int i=0;i<100;i++){
                var message=channel.basicGet(QUEUE,false);
                if(message==null)break;
                String id=new String(message.getBody(),StandardCharsets.US_ASCII);
                if(id.matches("[0-9a-f-]{36}"))consume(id);
                channel.basicAck(message.getEnvelope().getDeliveryTag(),false);
            }
            failures=0;
        }catch(Exception e){
            disconnect(); // unacknowledged deliveries return to the broker
            if(failures==0)org.slf4j.LoggerFactory.getLogger(getClass()).warn("Message delivery unavailable, retrying");
            failures=Math.min(6,failures+1);
        }finally{
            if(!worker.isShutdown())worker.schedule(this::tick,500L<<failures,TimeUnit.MILLISECONDS);
        }
    }
    void consume(String id){
        tx.executeWithoutResult(status->{
            var db=store.db;
            var ops=db.queryForList("SELECT operation FROM delivery_outbox WHERE id=? FOR UPDATE",String.class,id);
            if(ops.isEmpty()||db.queryForObject("SELECT COUNT(*) FROM delivery_inbox WHERE id=?",Integer.class,id)!=0)return;
            db.update("INSERT INTO delivery_inbox(id) VALUES(?)",id);
            db.update("INSERT INTO operation_count VALUES(?,1) ON DUPLICATE KEY UPDATE total=total+1",ops.getFirst());
        });
    }
    private void disconnect(){
        if(connection!=null)try{connection.abort(1000);}catch(Exception ignored){}
        connection=null;channel=null;
    }
    @PreDestroy void stop(){
        worker.shutdownNow();
        disconnect();
    }
}
