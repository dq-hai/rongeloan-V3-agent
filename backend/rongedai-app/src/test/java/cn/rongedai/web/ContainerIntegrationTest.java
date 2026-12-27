package cn.rongedai.web;

import static org.junit.jupiter.api.Assertions.*;
import java.util.UUID;
import java.util.concurrent.*;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.containers.MySQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

@SpringBootTest
@ActiveProfiles("db")
@Testcontainers(disabledWithoutDocker=true)
class ContainerIntegrationTest {
    @Container static final MySQLContainer<?> MYSQL=new MySQLContainer<>("mysql:8.4");
    @DynamicPropertySource
    static void properties(DynamicPropertyRegistry props){
        props.add("RONG_DB_URL",MYSQL::getJdbcUrl);
        props.add("RONG_DB_USER",MYSQL::getUsername);
        props.add("RONG_DB_PASSWORD",MYSQL::getPassword);
        var key=new byte[32];
        new java.security.SecureRandom().nextBytes(key);
        props.add("RONG_JWT_SECRET",()->java.util.Base64.getEncoder().encodeToString(key));
        props.add("RONG_AMQP_URL",()->"");
        props.add("RONG_REDIS_URL",()->"");
    }
    @Autowired EventRelay relay;
    @Autowired JdbcTemplate db;

    @Test void duplicateDeliveriesHaveOneEffect() throws Exception {
        String id=UUID.randomUUID().toString();
        db.update("INSERT INTO delivery_outbox(id,operation) VALUES(?,'test')",id);
        try(var tasks=Executors.newFixedThreadPool(8)){
            var results=new java.util.ArrayList<Future<?>>();
            for(int i=0;i<20;i++)results.add(tasks.submit(()->relay.consume(id)));
            for(var result:results)result.get(15,TimeUnit.SECONDS);
        }
        assertEquals(1L,db.queryForObject("SELECT total FROM operation_count WHERE operation='test'",Long.class));
        assertEquals(1L,db.queryForObject("SELECT COUNT(*) FROM delivery_inbox",Long.class));
    }
}
