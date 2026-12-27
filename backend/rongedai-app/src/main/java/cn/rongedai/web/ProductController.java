package cn.rongedai.web;

import cn.rongedai.common.*;
import cn.rongedai.security.DataScope;
import com.fasterxml.jackson.databind.*;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import java.math.BigDecimal;
import java.time.*;
import java.util.*;
import org.springframework.context.annotation.Profile;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import static cn.rongedai.web.BusinessStore.*;

@RestController
@Profile("db | prod")
@RequestMapping("/api/v3/products")
@Transactional
public class ProductController {
    private final BusinessStore store;
    private final JdbcTemplate db;
    private final CatalogCache catalog;
    ProductController(BusinessStore s,CatalogCache catalog){store=s;db=s.db;this.catalog=catalog;}
    static final Set<String> METHODS=Set.of("等额本息","等额本金","先息后本","到期一次性还本付息");
    public record Product(@NotBlank @Size(max=100) String name,
        @NotNull @DecimalMin("0") @DecimalMax("100") @Digits(integer=3,fraction=6) BigDecimal rate,
        @NotNull @DecimalMin("0") @DecimalMax("99") @Digits(integer=2,fraction=6) BigDecimal fee,
        @NotNull @Positive @Digits(integer=16,fraction=2) BigDecimal minAmount,
        @NotNull @Positive @Digits(integer=16,fraction=2) BigDecimal maxAmount,
        @Min(1) int minTerm, @Max(600) int maxTerm,
        @Min(18) int minAge, @Max(120) int maxAge,
        @NotEmpty Set<@NotBlank String> methods, @Size(max=64) String category,
        @Size(max=600) String sellingPoints,@Size(max=2000) String description,
        boolean active, boolean upcoming,int version) {}

    @PostMapping
    @PreAuthorize("hasAuthority('product.write')")
    public Object create(@Valid @RequestBody Product p) {return save(0,p);}

    @PutMapping("/{id}")
    @PreAuthorize("hasAuthority('product.write')")
    public Object update(@PathVariable long id,@Valid @RequestBody Product p){
        valid(id>0,"产品编号无效");
        return save(id,p);
    }

    private Object save(long key,Product p){
        valid(p.minAmount.compareTo(p.maxAmount)<=0 && p.minTerm<=p.maxTerm && p.minAge<=p.maxAge &&
            METHODS.containsAll(p.methods) && !(p.active && p.upcoming),"金额、期限、年龄、还款方式或状态不合法");
        return store.write("product.save",List.of(key,p),()->persist(store,key,p));
    }
    static Map<String,Object> persist(BusinessStore store,long key,Product p) {
            var db=store.db;
            long id=key;
            int v=1;
            if(id==0) {
                db.update("INSERT INTO product(code,active) VALUES(?,?)",UUID.randomUUID().toString(),p.active);
                id=store.id();
            } else {
                unchanged(db.update("UPDATE product SET active=?,version=version+1 WHERE id=? AND version=? AND archived=0",p.active,id,p.version)==1);
                v=p.version+1;
            }
            var doc=store.mapper.valueToTree(p);
            ((com.fasterxml.jackson.databind.node.ObjectNode)doc).put("version",v);
            db.update("INSERT INTO product_version VALUES(?,?,?,?,?,?,?,?,?,?)",
                id,v,p.name,p.rate,p.fee,p.minAmount,p.maxAmount,p.minTerm,p.maxTerm,store.json(doc));
            return Map.of("id",id,"version",v);
    }
    @DeleteMapping("/{id}")
    @PreAuthorize("hasAuthority('product.write')")
    public Object remove(@PathVariable long id,@RequestParam int version) {
        return store.write("product.archive",List.of(id,version),()->{
            unchanged(db.update("UPDATE product SET active=0,archived=1 WHERE id=? AND version=? AND archived=0",id,version)==1);
            valid(db.queryForObject("SELECT COUNT(*) FROM loan_case WHERE product_id=?",Long.class,id)==0,"该产品已有申请，请改用下架");
            return Map.of("id",id);
        });
    }

    @GetMapping
    public Object products(){
        return catalog.products(()->db.query("""
            SELECT p.id,p.code,CAST(v.terms AS CHAR) FROM product p JOIN product_version v
            ON v.product_id=p.id AND v.version=p.version WHERE p.archived=0 ORDER BY p.id
            """,(rs,i)->Map.of("id",rs.getLong(1),"code",rs.getString(2),"product",store.read(rs.getString(3)))));
    }
    @GetMapping("/{id}")
    public Object detail(@PathVariable long id,@RequestParam(required=false) Integer version){
        return store.read(store.one("""
            SELECT CAST(v.terms AS CHAR) AS body FROM product p JOIN product_version v
            ON p.id=v.product_id AND v.version=IFNULL(?,p.version) WHERE p.id=?
            """,version,id).get("body").toString());
    }
}
