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
@RequestMapping("/api/v3/customers")
@Transactional
public class CustomerAccessController {
    private final BusinessStore store;
    private final JdbcTemplate db;
    CustomerAccessController(BusinessStore store){this.store=store;db=store.db;}

    public record Contact(@NotBlank @Size(max=64) String name,
                          @NotBlank @Pattern(regexp="[0-9+ -]{6,24}") String phone) {}
    public record ProfileData(@NotBlank @Size(max=80) String name,
        @NotBlank @Size(max=64) String shop,@Size(max=64) String city,@Size(max=64) String occupation,
        @Past LocalDate birth,@PastOrPresent LocalDate employed,
        @DecimalMin("0") @Digits(integer=16,fraction=2) BigDecimal assets,
        @DecimalMin("0") @Digits(integer=16,fraction=2) BigDecimal liabilities,
        @Size(max=3) List<@NotNull @DecimalMin("0") @DecimalMax("1") BigDecimal> scores,
        @Size(max=20) Set<@NotBlank @Size(max=20) String> tags,
        @Size(max=8) List<@NotNull @Valid Contact> contacts, long version) {}

    @PostMapping
    @PreAuthorize("hasAuthority('customer.write')")
    public Object create(@Valid @RequestBody ProfileData data) {
        return store.write("customer.create",data,()->{
            db.update("INSERT INTO customer(code,name,owner_id,department_id) SELECT ?,?,id,department_id FROM staff WHERE id=?",
                UUID.randomUUID().toString(),data.name().strip(),actor());
            long id=store.id();
            save(id,1,data);
            return Map.of("id",id,"version",1);
        });
    }
    @PutMapping("/{id}")
    @PreAuthorize("hasAuthority('customer.write')")
    public Object edit(@PathVariable long id,@Valid @RequestBody ProfileData data) {
        store.scope.requireCustomer(actor(),id,"customer.write");
        return store.write("customer.edit",List.of(id,data),()->{
            unchanged(db.update("UPDATE customer SET name=?,version=version+1 WHERE id=? AND version=?",
                data.name().strip(),id,data.version())==1);
            save(id,data.version()+1,data);
            return Map.of("id",id,"version",data.version()+1);
        });
    }
    private void save(long id,long version,ProfileData data) {
        valid(data.birth()==null || data.employed()==null || data.birth().isBefore(data.employed()),"日期顺序无效");
        var profile=store.json(data);
        db.update("""
            INSERT INTO customer_detail(customer_id,profile,birth_date,employed_date)
            VALUES(?,?,?,?) AS new ON DUPLICATE KEY UPDATE profile=new.profile,
            birth_date=new.birth_date,employed_date=new.employed_date
            """,id,profile,data.birth(),data.employed());
        db.update("INSERT INTO customer_revision(customer_id,version,actor_id,profile) VALUES(?,?,?,?)",
            id,version,actor(),profile);
    }
    @GetMapping("/{id}")
    @PreAuthorize("hasAuthority('customer.read')")
    @Transactional(readOnly=true)
    public Object detail(@PathVariable long id){
        store.scope.requireCustomer(actor(),id,"customer.read");
        var row=store.one("""
            SELECT c.id,c.code,c.name,c.frozen,c.watch,c.version,CAST(d.profile AS CHAR) AS profile
            FROM customer c LEFT JOIN customer_detail d ON d.customer_id=c.id WHERE c.id=?
            """,id);
        if(row.get("profile")!=null){
            var data=(com.fasterxml.jackson.databind.node.ObjectNode)store.read(row.remove("profile").toString());
            data.remove("version");
            for(var c:data.path("contacts")){
                var phone=c.path("phone").asText();
                ((com.fasterxml.jackson.databind.node.ObjectNode)c).put("phone","****"+phone.substring(phone.length()-4));
            }
            row.put("profile",data);
        }
        row.put("changes",db.queryForList("SELECT version,actor_id,created_at FROM customer_revision WHERE customer_id=? ORDER BY version DESC LIMIT 50",id));
        row.put("materials",db.queryForList("SELECT id,case_id,content_type,bytes_size,sha256 FROM stored_file WHERE customer_id=? ORDER BY uploaded_at DESC",id));
        return row;
    }
    @GetMapping
    @PreAuthorize("hasAuthority('customer.read')")
    @Transactional(readOnly=true)
    public Object list(@RequestParam(defaultValue="") String q,@RequestParam(defaultValue="1") int page){
        valid(page>0 && page<100000,"页码无效");
        String where="""
            FROM customer c WHERE (LOCATE(?,c.name)>0 OR c.code=?) AND EXISTS (
            SELECT 1 FROM staff s JOIN staff_role sr ON sr.staff_id=s.id
            JOIN app_role r ON sr.role_code=r.code JOIN role_permission p ON p.role_code=r.code
            WHERE s.id=? AND p.permission_code='customer.read' AND
            (r.data_scope='ALL' OR (c.department_id=s.department_id AND
            (r.data_scope='DEPARTMENT' OR c.owner_id=s.id))))
            """;
        return Map.of("total",db.queryForObject("SELECT COUNT(*) "+where,Long.class,q,q,actor()),
            "rows",db.queryForList("SELECT id,code,name,frozen,watch,version "+where+" ORDER BY id DESC LIMIT 20 OFFSET ?",q,q,actor(),(page-1)*20));
    }
}
