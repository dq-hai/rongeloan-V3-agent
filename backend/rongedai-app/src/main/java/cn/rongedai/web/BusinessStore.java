package cn.rongedai.web;

import cn.rongedai.common.*;
import cn.rongedai.security.DataScope;
import com.fasterxml.jackson.databind.*;
import java.util.*;
import java.util.function.Supplier;
import java.security.MessageDigest;
import java.nio.charset.StandardCharsets;
import org.slf4j.MDC;
import org.springframework.context.annotation.Profile;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionSynchronizationManager;

@Service
@Profile("db | prod")
public class BusinessStore {
    @org.springframework.beans.factory.annotation.Value("${RONG_AMQP_URL:}")
    private String broker;
    final JdbcTemplate db;
    final DataScope scope;
    final ObjectMapper mapper;

    BusinessStore(JdbcTemplate db,DataScope scope,ObjectMapper mapper){
        this.db=db;
        this.scope=scope;
        this.mapper=mapper;
    }
    static long actor(){
        return Long.parseLong(SecurityContextHolder.getContext().getAuthentication().getName());
    }
    static void valid(boolean ok,String reason) {
        if(!ok)throw new BusinessException(HttpStatus.UNPROCESSABLE_ENTITY,"INVALID_INPUT",reason);
    }
    static void unchanged(boolean ok) {
        if(!ok)throw new BusinessException(HttpStatus.CONFLICT,"CONFLICT","版本或请求内容冲突");
    }
    static void allowed(boolean ok) {
        if(!ok)throw new BusinessException(HttpStatus.FORBIDDEN,"FORBIDDEN","无权执行此操作");
    }
    String json(Object value) {
        try {return mapper.writeValueAsString(value);}
        catch(Exception e){throw new IllegalArgumentException("Invalid JSON",e);}
    }
    JsonNode read(String value) {
        try {return mapper.readTree(value);}
        catch(Exception e){throw new IllegalArgumentException("Invalid JSON",e);}
    }
    public static String sha(byte[] bytes){
        try {return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));}
        catch(Exception e){throw new IllegalStateException(e);}
    }
    Map<String,Object> one(String sql,Object...args){
        var rows=db.queryForList(sql,args);
        if(rows.isEmpty())throw new BusinessException(HttpStatus.NOT_FOUND,"NOT_FOUND","未找到对应记录");
        return rows.getFirst();
    }
    long id(){
        if(!TransactionSynchronizationManager.isActualTransactionActive())throw new IllegalStateException();
        return db.queryForObject("SELECT LAST_INSERT_ID()",Long.class);
    }
    Object write(String operation,Object input,Supplier<Map<String,Object>> work) {
        if(!TransactionSynchronizationManager.isActualTransactionActive())throw new IllegalStateException();
        var key=MDC.get("requestId");
        var hash=sha((operation+"\n"+json(input)).getBytes(StandardCharsets.UTF_8));
        // Serialize identical request IDs before changing any business row.
        db.update("INSERT INTO request_receipt VALUES (?,?,?,JSON_OBJECT(),UTC_TIMESTAMP(3)) ON DUPLICATE KEY UPDATE request_id=request_id",actor(),key,hash);
        var receipt=one("SELECT payload_hash,CAST(result AS CHAR) AS response FROM request_receipt WHERE actor_id=? AND request_id=? FOR UPDATE",actor(),key);
        unchanged(hash.equals(receipt.get("payload_hash")));
        var old=read(receipt.get("response").toString());
        if(!old.isEmpty())return old;
        var result=work.get();
        if(operation.startsWith("product."))db.update("UPDATE catalog_epoch SET revision=UUID() WHERE id=1");
        if(!broker.isBlank())db.update("INSERT INTO delivery_outbox(id,operation) VALUES(?,?)",UUID.randomUUID().toString(),operation);
        db.update("UPDATE request_receipt SET result=? WHERE actor_id=? AND request_id=?",json(result),actor(),key);
        db.update("INSERT INTO audit_log(actor_id,request_id,action,target_id,result) VALUES(?,?,?,?,'OK')",
            actor(),key,operation,String.valueOf(result.get("id")));
        return result;
    }
}
