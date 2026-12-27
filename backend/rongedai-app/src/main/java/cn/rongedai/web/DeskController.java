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
@RequestMapping("/api/v3")
@Transactional(readOnly=true)
public class DeskController {
    private final BusinessStore s;
    DeskController(BusinessStore s) { this.s=s; }

    private static final String SCOPE="""
        WHERE EXISTS (SELECT 1 FROM staff a JOIN staff_role sr ON sr.staff_id=a.id
          JOIN app_role r ON r.code=sr.role_code JOIN role_permission p ON p.role_code=r.code
          WHERE a.id=? AND a.status='ACTIVE' AND p.permission_code=?
          AND (r.data_scope='ALL' OR (a.department_id=c.department_id AND
            (r.data_scope='DEPARTMENT' OR (r.data_scope='SELF' AND c.owner_id=a.id)))))
        """;

    @GetMapping("/desk")
    public Object page(@RequestParam(defaultValue="0") int offset,
                       @RequestParam(defaultValue="0") long customerId,
                       @RequestParam(defaultValue="200") int size) {
        valid(offset>=0 && customerId>=0 && size>0 && size<=200,"请检查分页");
        if(customerId>0){
            s.scope.requireCustomer(actor(),customerId,"customer.read");
            s.scope.requireCustomer(actor(),customerId,"case.read");
        }
        var customers=s.db.queryForList("""
            SELECT c.id,c.code,c.name,c.frozen,c.watch,c.version,
              CAST(JSON_REMOVE(d.profile,'$.contacts','$.assets','$.liabilities') AS CHAR) AS profile
            FROM customer c JOIN customer_detail d ON d.customer_id=c.id
            """+SCOPE+" AND (?=0 OR c.id=?) ORDER BY c.id DESC LIMIT ? OFFSET ?",actor(),"customer.read",customerId,customerId,size,offset);
        customers.forEach(c->c.put("profile",s.read(c.get("profile").toString())));
        var cases=s.db.queryForList("""
            SELECT l.id,l.customer_id,l.state,l.version,l.amount,l.term_months,l.approved_amount,l.approved_term,
              l.product_id,l.repayment_method,CAST(v.terms AS CHAR) AS terms,
              UNIX_TIMESTAMP(l.created_at)*1000 AS created,UNIX_TIMESTAMP(l.funded_at)*1000 AS startTime,
              CAST(l.details->'$.missing' AS CHAR) AS missing,COALESCE(a.display_name,b.display_name) AS owner,
              (SELECT JSON_LENGTH(e.evidence,'$.hits') FROM risk_evaluation e WHERE e.case_id=l.id ORDER BY e.id DESC LIMIT 1) AS hits,
              (SELECT SUM(i.principal-i.paid_principal) FROM installment i WHERE i.case_id=l.id) AS balance,
              (SELECT MIN(i.due_date) FROM installment i WHERE i.case_id=l.id AND
                i.principal+i.interest>i.paid_principal+i.paid_interest) AS due,
              t.version AS taskVersion,t.next_contact,t.assignee,t.promised_on
            FROM loan_case l JOIN customer c ON c.id=l.customer_id
            JOIN product_version v ON l.product_id=v.product_id AND v.version=l.product_version
            JOIN staff b ON b.id=l.creator_id LEFT JOIN staff a ON a.id=l.details->>'$.assignee'
            LEFT JOIN collection_task t ON t.case_id=l.id
            """+SCOPE+" AND (?=0 OR c.id=?) ORDER BY l.created_at DESC,l.id LIMIT ? OFFSET ?",actor(),"case.read",customerId,customerId,size,offset);
        for(var row:cases)for(String key:List.of("terms","missing"))
            row.put(key,s.read(Objects.toString(row.get(key),"[]")));
        return Map.of("customers",customers,"cases",cases,"today",LocalDate.now(ZoneId.of("Asia/Shanghai")));
    }

    @GetMapping("/desk/recent")
    @PreAuthorize("hasAuthority('case.read')")
    public Object recent(@RequestParam(defaultValue="ALL") String stage) {
        String filter=switch(stage){
            case "ALL" -> "";
            case "OPEN" -> " AND l.state IN ('INITIAL','SUPPLEMENT','REVIEW','CONTRACT','FUNDING')";
            case "INITIAL","REVIEW","SUPPLEMENT","ACTIVE","SETTLED","REJECTED","CONTRACT","DRAFT" ->
                " AND l.state=?";
            default -> throw new BusinessException(HttpStatus.UNPROCESSABLE_ENTITY,"INVALID_STAGE","无效的申请状态");
        };
        Object[] args=filter.endsWith("?") ? new Object[]{actor(),"case.read",stage} : new Object[]{actor(),"case.read"};
        return s.db.queryForList("""
            SELECT l.id,l.state,l.amount,l.term_months,UNIX_TIMESTAMP(l.created_at)*1000 AS created
            FROM loan_case l JOIN customer c ON c.id=l.customer_id
            """+SCOPE+filter+" ORDER BY l.created_at DESC,l.id LIMIT 5",args);
    }

    @GetMapping("/desk/logs")
    public Object logs(@RequestParam(defaultValue="") String q,@RequestParam(defaultValue="") String requestId,@RequestParam(defaultValue="1") int page,
                       @RequestParam(defaultValue="20") int size) {
        valid(requestId.length()<=80 && page>=1 && page<=1000000 && size>0 && size<=100 && q.length()<=200,"请检查检索条件");
        var where="""
             FROM audit_log l WHERE (l.actor_id=? OR EXISTS (
               SELECT 1 FROM staff_role sr JOIN role_permission rp ON sr.role_code=rp.role_code
               WHERE sr.staff_id=? AND rp.permission_code='audit.read'))
             AND LOCATE(?,CONCAT_WS(' ',l.actor_id,l.request_id,l.action,l.target_id,l.result,l.created_at))>0
            """;
        var args=new ArrayList<Object>(List.of(actor(),actor(),q));
        if(!requestId.isBlank()){
            where+=" AND l.request_id=?";
            args.add(requestId);
        }
        long total=s.db.queryForObject("SELECT COUNT(*)"+where,Long.class,args.toArray());
        args.add(size);
        args.add((page-1)*size);
        return Map.of("total",total,
            "rows",s.db.queryForList("SELECT l.actor_id,l.request_id,l.action,l.target_id,l.result,UNIX_TIMESTAMP(l.created_at)*1000 AS time"+where+
              " ORDER BY l.id DESC LIMIT ? OFFSET ?",args.toArray()));
    }

    @GetMapping("/receipts/{requestId}")
    public Object receipt(@PathVariable String requestId) {
        return s.read(s.one("SELECT CAST(result AS CHAR) AS body FROM request_receipt WHERE actor_id=? AND request_id=?",
            actor(),requestId).get("body").toString());
    }
}
