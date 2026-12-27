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

import cn.rongedai.finance.PaymentPlan;

@RestController
@Profile("db | prod")
@RequestMapping("/api/v3/finance")
@Transactional
public class FinanceController {
    private final BusinessStore s;
    private final JdbcTemplate db;
    FinanceController(BusinessStore s){this.s=s;db=s.db;}
    public record Posting(@Positive long version,@NotBlank @Pattern(regexp="[A-Za-z0-9._-]{1,80}") String reference,
        @Positive @Digits(integer=16,fraction=2) BigDecimal amount,boolean confirm,Long reverseId){}
    public record Request(@Positive long version,boolean confirm,@NotBlank @Size(max=500) String note){}
    private void require(String id,String permission){
        var row=s.one("SELECT customer_id FROM loan_case WHERE id=?",id);
        s.scope.requireCustomer(actor(),((Number)row.get("customer_id")).longValue(),permission);
    }
    private Map<String,Object> lock(String id,long version) {
        var row=s.one("""
            SELECT c.*,p.rate_pct,p.fee_pct,u.frozen
            FROM loan_case c JOIN customer u ON c.customer_id=u.id JOIN product_version p
            ON p.product_id=c.product_id AND p.version=c.product_version WHERE c.id=? FOR UPDATE
            """,id);
        unchanged(((Number)row.get("version")).longValue()==version);
        return row;
    }
    private void advance(String id,long v,String from,String to,String action,String note) {
        unchanged(db.update("UPDATE loan_case SET state=?,version=version+1 WHERE id=? AND version=?",to,id,v)==1);
        db.update("INSERT INTO approval_event(case_id,actor_id,from_state,to_state,action,note) VALUES(?,?,?,?,?,?)",
            id,actor(),from,to,action,note);
    }
    @PostMapping("/{id}/request")
    @PreAuthorize("hasAuthority('finance.request')")
    public Object request(@PathVariable String id,@Valid @RequestBody Request input){
        require(id,"finance.request");
        return s.write("finance.request",List.of(id,input),()->{
            var row=lock(id,input.version);
            unchanged("CONTRACT".equals(row.get("state")));
            valid(input.confirm,"请确认已签约");
            allowed(!Boolean.TRUE.equals(row.get("frozen")) && (Long)row.get("creator_id")!=actor());
            db.update("UPDATE loan_case SET funding_requester=? WHERE id=?",actor(),id);
            advance(id,input.version,"CONTRACT","FUNDING","签约确认与申请放款",input.note);
            return Map.of("id",id,"version",input.version+1,"state","FUNDING");
        });
    }
    private static final ZoneId ZONE=ZoneId.of("Asia/Shanghai");
    private BigDecimal balance(String id){
        return db.queryForObject("""
            SELECT COALESCE(SUM(principal-paid_principal+interest-paid_interest),0)
            FROM installment WHERE case_id=?
            """,BigDecimal.class,id);
    }
    private List<Map<String,Object>> schedule(String id){
        return db.queryForList("SELECT * FROM installment WHERE case_id=? ORDER BY period_no",id);
    }

    @PostMapping("/{id}/{operation:disburse|repay|settle|reverse}")
    @PreAuthorize("hasAuthority('finance.write')")
    public Object post(@PathVariable String id,@PathVariable String operation,@Valid @RequestBody Posting input){
        require(id,"finance.write");
        valid(input.confirm,"请确认模拟交易");
        return s.write("finance."+operation,List.of(id,input),()->{
            var row=lock(id,input.version);
            String from=row.get("state").toString();
            String to,kind;
            var amount=input.amount;
            Long reversed=null;
            String before=null;
            if(operation.equals("disburse")){
                unchanged(from.equals("FUNDING"));
                allowed((Long)row.get("funding_requester")!=actor() && (Long)row.get("creator_id")!=actor()
                    && !Boolean.TRUE.equals(row.get("frozen")));
                valid(amount!=null && amount.compareTo((BigDecimal)row.get("approved_amount"))==0,"请核对放款金额");
                var result=PaymentPlan.quote(amount,(Integer)row.get("approved_term"),(String)row.get("repayment_method"),
                    (BigDecimal)row.get("rate_pct"),(BigDecimal)row.get("fee_pct"),LocalDate.now(ZONE));
                for(var r:result.plan()){
                    db.update("INSERT INTO installment(case_id,period_no,due_date,principal,interest) VALUES(?,?,?,?,?)",
                        id,r.period(),r.due(),r.principal(),r.interest());
                }
                db.update("UPDATE loan_case SET funded_at=UTC_TIMESTAMP(3) WHERE id=?",id);
                kind="DISBURSE";to="ACTIVE";
            }else if(operation.equals("reverse")){
                unchanged(Set.of("ACTIVE","SETTLED").contains(from));
                valid(input.reverseId!=null && input.amount==null,"仅指定原回款流水");
                var orig=s.one("""
                    SELECT e.id,e.amount,CAST(e.snapshot AS CHAR) AS snapshot FROM ledger_entry e
                    WHERE e.case_id=? AND e.kind='REPAY' AND NOT EXISTS
                    (SELECT 1 FROM ledger_entry r WHERE r.reversed_id=e.id)
                    ORDER BY e.id DESC LIMIT 1 FOR UPDATE
                    """,id);
                unchanged(input.reverseId.equals(orig.get("id")));
                amount=(BigDecimal)orig.get("amount");
                reversed=input.reverseId;
                for(var part:s.read(orig.get("snapshot").toString())){
                    unchanged(db.update("""
                        UPDATE installment SET paid_principal=?,paid_interest=?,version=version+1
                        WHERE case_id=? AND period_no=?
                        """,part.get("p").decimalValue(),part.get("i").decimalValue(),id,part.get("n").asInt())==1);
                }
                kind="REVERSAL";to="ACTIVE";
            }else{
                unchanged(from.equals("ACTIVE"));
                var outstanding=balance(id);
                valid(amount!=null && amount.compareTo(outstanding)<=0,"回款金额超出剩余应还");
                if(operation.equals("settle"))valid(amount.compareTo(outstanding)==0,"请核对全额结清金额");
                var remaining=amount;
                var snapshot=new ArrayList<Map<String,Object>>();
                for(var r:schedule(id)){
                    if(remaining.signum()==0)break;
                    BigDecimal paidP=(BigDecimal)r.get("paid_principal"), paidI=(BigDecimal)r.get("paid_interest");
                    BigDecimal i=remaining.min(((BigDecimal)r.get("interest")).subtract(paidI));
                    remaining=remaining.subtract(i);
                    BigDecimal p=remaining.min(((BigDecimal)r.get("principal")).subtract(paidP));
                    remaining=remaining.subtract(p);
                    if(i.signum()==0 && p.signum()==0)continue;
                    snapshot.add(Map.of("n",r.get("period_no"),"p",paidP,"i",paidI));
                    db.update("UPDATE installment SET paid_principal=?,paid_interest=?,version=version+1 WHERE case_id=? AND period_no=?",
                        paidP.add(p),paidI.add(i),id,r.get("period_no"));
                }
                unchanged(remaining.signum()==0);
                before=s.json(snapshot);
                kind="REPAY";to=balance(id).signum()==0?"SETTLED":"ACTIVE";
            }
            db.update("""
                INSERT INTO ledger_entry(case_id,channel,reference_no,kind,amount,reversed_id,actor_id,snapshot)
                VALUES(?,'mock',?,?,?,?,?,?)
                """,id,input.reference,kind,amount,reversed,actor(),before);
            long entry=s.id();
            advance(id,input.version,from,to,kind,input.reference);
            return Map.of("id",id,"ledgerId",entry,"version",input.version+1,"state",to,
                "outstanding",balance(id),"channel","mock");
        });
    }

    @GetMapping("/{id}")
    @PreAuthorize("hasAuthority('case.read')")
    public Object statement(@PathVariable String id){
        require(id,"case.read");
        var ledger=db.queryForList("""
            SELECT id,channel,reference_no,kind,amount,reversed_id,created_at FROM ledger_entry
            WHERE case_id=? ORDER BY id
            """,id);
        var net=db.queryForObject("""
            SELECT COALESCE(SUM(CASE kind WHEN 'REPAY' THEN amount WHEN 'REVERSAL' THEN -amount ELSE 0 END),0)
            FROM ledger_entry WHERE case_id=?
            """,BigDecimal.class,id);
        var totals=s.one("""
            SELECT COALESCE(SUM(paid_principal+paid_interest),0) AS paid,COALESCE(SUM(principal),0) AS principal,
            COALESCE(SUM(principal-paid_principal),0) AS remaining FROM installment WHERE case_id=?
            """,id);
        var funded=db.queryForObject("SELECT COALESCE(SUM(amount),0) FROM ledger_entry WHERE case_id=? AND kind='DISBURSE'",BigDecimal.class,id);
        return Map.of("plan",schedule(id),"ledger",ledger,"outstanding",balance(id),
            "remainingPrincipal",totals.get("remaining"),"netPaid",net,"funded",funded,
            "balanced",net.compareTo((BigDecimal)totals.get("paid"))==0 && funded.compareTo((BigDecimal)totals.get("principal"))==0);
    }
}
