package cn.rongedai.web;

import jakarta.annotation.PreDestroy;
import java.util.function.Supplier;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Service;
import redis.clients.jedis.JedisPooled;

@Service
@Profile("db | prod")
class CatalogCache {
    private final BusinessStore s;
    private final JedisPooled redis;
    CatalogCache(BusinessStore s,@Value("${RONG_REDIS_URL:}") String url){
        this.s=s;
        redis=url.isBlank()?null:new JedisPooled(java.net.URI.create(url),600);
    }
    @PreDestroy void close(){ if(redis!=null)redis.close(); }

    // The SQL revision changes in the same transaction as the product. Stale entries expire unreachable.
    Object products(Supplier<Object> sql){
        if(redis==null)return sql.get();
        var key="rong:products:"+s.db.queryForObject("SELECT revision FROM catalog_epoch WHERE id=1",String.class);
        try {
            var cached=redis.get(key);
            if(cached!=null){
                var list=s.read(cached);
                if(list.isArray())return list;
            }
        }catch(RuntimeException unavailable){return sql.get();}
        var result=sql.get();
        try{redis.setex(key,60,s.json(result));}
        catch(RuntimeException unavailable){/* Product reads can always use MySQL. */}
        return result;
    }
}
