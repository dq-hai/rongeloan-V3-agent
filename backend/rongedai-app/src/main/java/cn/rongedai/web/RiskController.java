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

import cn.rongedai.risk.RuleEngine;
import cn.rongedai.risk.RuleEngine.*;
import com.fasterxml.jackson.core.type.TypeReference;

@RestController
@Profile("db | prod")
@RequestMapping("/api/v3/risk")
@Transactional
public class RiskController {
    final BusinessStore s;
    final RiskService engine;
    RiskController(BusinessStore s,RiskService engine){this.s=s;this.engine=engine;}

    @GetMapping("/active")
    @PreAuthorize("hasAuthority('strategy.write')")
    public Object active(){
        int v=engine.published();
        return Map.of("version",v,"rules",engine.rules(v));
    }

    @GetMapping("/strategies")
    @PreAuthorize("hasAuthority('strategy.write')")
    public Object strategies(){
        return s.db.query("SELECT version,status,CAST(rules AS CHAR) FROM risk_strategy ORDER BY version DESC LIMIT 100",
            (rs,i)->Map.of("version",rs.getInt(1),"status",rs.getString(2),"rules",s.read(rs.getString(3))));
    }
    @PostMapping("/strategies")
    @PreAuthorize("hasAuthority('strategy.write')")
    public Object draft(@RequestBody List<Rule> rules){
        valid(RuleEngine.valid(rules),"请检查规则编号、比较条件、分值及生效日期");
        return s.write("risk.draft",rules,()->{
            s.db.update("UPDATE strategy_control SET latest=latest+1 WHERE id=1");
            int v=s.db.queryForObject("SELECT latest FROM strategy_control WHERE id=1",Integer.class);
            s.db.update("INSERT INTO risk_strategy(version,rules,status,actor_id) VALUES(?,?,'DRAFT',?)",v,s.json(rules),actor());
            return Map.of("id",v,"status","DRAFT");
        });
    }
    public record Publish(int previous,boolean confirm){}
    @PostMapping("/strategies/{version}/publish")
    @PreAuthorize("hasAuthority('strategy.write')")
    public Object publish(@PathVariable int version,@RequestBody Publish input){
        valid(input.confirm && version>0,"需确认发布");
        return s.write("risk.publish",List.of(version,input),()->{
            int now=s.db.queryForObject("SELECT IFNULL(published,0) FROM strategy_control WHERE id=1 FOR UPDATE",Integer.class);
            unchanged(input.previous==now);
            s.db.update("UPDATE risk_strategy SET status='RETIRED' WHERE version=?",now);
            unchanged(s.db.update("UPDATE risk_strategy SET status='PUBLISHED' WHERE version=? AND status='DRAFT'",version)==1);
            s.db.update("UPDATE strategy_control SET published=? WHERE id=1",version);
            return Map.of("id",version,"previous",now);
        });
    }

    @GetMapping("/strategies/{version}/replay")
    @PreAuthorize("hasAuthority('strategy.write')")
    @Transactional(readOnly=true)
    public Object replay(@PathVariable int version){
        valid(version>0,"请选择版本");
        int old=engine.published();
        var current=engine.rules(old);
        return replay(old,current,version,engine.rules(version));
    }

    @PostMapping("/preview")
    @PreAuthorize("hasAuthority('strategy.write')")
    @Transactional(readOnly=true)
    public Object preview(@RequestBody List<Rule> candidate){
        valid(RuleEngine.valid(candidate),"请检查候选规则");
        int old=engine.published();
        return replay(old,engine.rules(old),0,candidate);
    }

    private Object replay(int old,List<Rule> current,int version,List<Rule> candidate){
        Map<String,List<String>> buckets=new LinkedHashMap<>();
        for(String k:List.of("added","removed","kept","neither"))buckets.put(k,new ArrayList<>());
        s.db.query("""
            SELECT c.id,c.product_id,CAST(c.initial_facts AS CHAR),c.created_at
            FROM loan_case c JOIN customer u ON u.id=c.customer_id JOIN staff a ON a.department_id=u.department_id
            WHERE a.id=? AND c.initial_facts IS NOT NULL AND c.state NOT IN ('DRAFT','WITHDRAWN') ORDER BY c.id
            """,rs->{
                var facts=s.mapper.convertValue(s.read(rs.getString(3)),new TypeReference<Map<Field,BigDecimal>>(){});
                LocalDate day=rs.getTimestamp(4).toInstant().atZone(ZoneId.of("Asia/Shanghai")).toLocalDate();
                boolean before=!RuleEngine.assess(old,current,rs.getLong(2),facts,day).hits().isEmpty();
                boolean after=!RuleEngine.assess(version,candidate,rs.getLong(2),facts,day).hits().isEmpty();
                buckets.get(before?(after?"kept":"removed"):(after?"added":"neither")).add(rs.getString(1));
            },actor());
        return Map.of("previous",old,"candidate",version,"groups",buckets);
    }
    long customer(String id){
        long customer=((Number)s.one("SELECT customer_id FROM loan_case WHERE id=?",id).get("customer_id")).longValue();
        s.scope.requireCustomer(actor(),customer,"risk.write");
        return customer;
    }
    @PostMapping("/cases/{id}/evaluate")
    @PreAuthorize("hasAuthority('risk.write')")
    public Object evaluate(@PathVariable String id) {
        customer(id);
        valid(engine.published()>0,"尚未发布策略");
        return s.write("risk.evaluate",id,()->{
            var report=engine.evaluate(id,false);
            return Map.of("id",s.id(),"report",report);
        });
    }
    @GetMapping("/cases/{id}")
    @PreAuthorize("hasAuthority('risk.write')")
    public Object history(@PathVariable String id) {
        customer(id);
        return s.db.query("SELECT id,CAST(evidence AS CHAR) FROM risk_evaluation WHERE case_id=? ORDER BY id DESC",
            (rs,i)->Map.of("id",rs.getLong(1),"report",s.read(rs.getString(2))),id);
    }
    public record Action(@NotBlank String action,@NotBlank @Size(max=500) String note,Long evaluationId,long version){}
    @PostMapping("/customers/{id}")
    @PreAuthorize("hasAuthority('risk.write')")
    public Object action(@PathVariable long id,@Valid @RequestBody Action a) {
        s.scope.requireCustomer(actor(),id,"risk.write");
        return s.write("risk.customer",List.of(id,a),()->{
            String set=switch(a.action){
                case "FREEZE" -> "frozen=1,";
                case "UNFREEZE" -> "frozen=0,";
                case "WATCH" -> "watch=1,";
                case "UNWATCH" -> "watch=0,";
                case "REVIEW","WARNING_REQUEST","PASSWORD_RESET_REQUEST" -> "";
                default -> throw new BusinessException(HttpStatus.BAD_REQUEST,"UNKNOWN_ACTION","无效操作");
            };
            if(a.action.equals("REVIEW")){
                valid(a.evaluationId!=null,"请选择核查记录");
                s.one("SELECT r.id FROM risk_evaluation r JOIN loan_case c ON c.id=r.case_id WHERE c.customer_id=? AND r.id=?",id,a.evaluationId);
            }else valid(a.evaluationId==null,"仅人工复核需要指定核查记录");
            unchanged(s.db.update("UPDATE customer SET "+set+"version=version+1 WHERE id=? AND version=?",id,a.version)==1);
            s.db.update("INSERT INTO risk_action(customer_id,actor_id,action,note,evaluation_id) VALUES(?,?,?,?,?)",
                id,actor(),a.action,a.note,a.evaluationId);
            return Map.of("id",id,"version",a.version+1);
        });
    }

    @GetMapping("/alerts")
    @PreAuthorize("hasAuthority('risk.write')")
    public Object alerts(@RequestParam(defaultValue="1") int page){
        valid(page>=1 && page<=100000,"页码无效");
        return s.db.query("""
          SELECT e.id,e.case_id,c.customer_id,e.strategy_version,CAST(e.evidence AS CHAR)
          FROM risk_evaluation e JOIN loan_case c ON c.id=e.case_id JOIN customer u ON u.id=c.customer_id
          JOIN staff a ON a.department_id=u.department_id
          WHERE a.id=? AND JSON_LENGTH(e.evidence,'$.hits')>0
          AND NOT EXISTS(SELECT 1 FROM risk_action h WHERE h.evaluation_id=e.id AND h.action='REVIEW')
          ORDER BY e.id DESC LIMIT 20 OFFSET ?
          """,(rs,i)->Map.of("id",rs.getLong(1),"caseId",rs.getString(2),"customer",rs.getLong(3),
            "version",rs.getInt(4),"report",s.read(rs.getString(5))),actor(),(page-1)*20);
    }

    @GetMapping("/customers/{id}")
    @PreAuthorize("hasAuthority('risk.write')")
    public Object history(@PathVariable long id){
        s.scope.requireCustomer(actor(),id,"risk.write");
        return s.db.queryForList("SELECT * FROM risk_action WHERE customer_id=? ORDER BY id DESC LIMIT 100",id);
    }
}
