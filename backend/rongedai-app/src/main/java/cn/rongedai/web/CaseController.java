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
@RequestMapping("/api/v3/cases")
@Transactional
public class CaseController {
    private final BusinessStore store;
    private final JdbcTemplate db;
    private final RiskService risk;
    CaseController(BusinessStore s,RiskService risk){store=s;db=s.db;this.risk=risk;}
    public record Apply(@Positive long customer,@Positive long product,
        @NotNull @Positive @Digits(integer=16,fraction=2) BigDecimal amount,
        @Positive int term,@NotBlank String method,@NotNull @Positive BigDecimal income,
        @NotNull @PositiveOrZero BigDecimal debt,@Min(0) int months,
        @NotBlank @Size(max=100) String purpose,@NotNull @Size(max=12) List<@NotBlank @Size(max=64) String> missing,
        boolean consent,boolean draft) {}

    @PostMapping
    @PreAuthorize("hasAuthority('case.create')")
    public Object create(@Valid @RequestBody Apply data){
        store.scope.requireCustomer(actor(),data.customer,"case.create");
        return store.write("case.create",data,()->{
            var c=store.one("""
                SELECT c.frozen,d.birth_date FROM customer c JOIN customer_detail d
                ON c.id=d.customer_id WHERE c.id=? FOR UPDATE
                """,data.customer);
            allowed(!Boolean.TRUE.equals(c.get("frozen")));
            var product=store.one("""
                SELECT p.version,CAST(v.terms AS CHAR) AS body FROM product p JOIN product_version v
                ON p.id=v.product_id AND p.version=v.version WHERE p.id=? AND p.active=1 FOR SHARE
                """,data.product);
            JsonNode terms=store.read(product.get("body").toString());
            valid(data.amount.compareTo(terms.get("minAmount").decimalValue())>=0
                && data.amount.compareTo(terms.get("maxAmount").decimalValue())<=0
                && data.term>=terms.get("minTerm").asInt() && data.term<=terms.get("maxTerm").asInt(),"金额或期限超出产品范围");
            valid(terms.path("methods").toString().contains(store.json(data.method)) && ProductController.METHODS.contains(data.method),"还款方式无效");
            valid(c.get("birth_date")!=null,"请先补充出生日期");
            int age=Period.between(LocalDate.parse(c.get("birth_date").toString()),LocalDate.now(ZoneId.of("Asia/Shanghai"))).getYears();
            valid(age>=terms.get("minAge").asInt() && age<=terms.get("maxAge").asInt(),"年龄不符合产品要求");
            valid(data.consent || data.draft,"需要客户授权");
            String id="RE"+UUID.randomUUID().toString().replace("-","");
            String state=data.draft?"DRAFT":"INITIAL";
            db.update("""
                INSERT INTO loan_case(id,customer_id,product_id,product_version,creator_id,state,amount,term_months,repayment_method,details)
                VALUES(?,?,?,?,?,?,?,?,?,?)
                """,id,data.customer,data.product,product.get("version"),actor(),state,data.amount,data.term,data.method,store.json(data));
            if(!data.draft)risk.evaluate(id,true);
            return Map.of("id",id,"version",1,"state",state);
        });
    }

    @GetMapping("/{id}")
    @PreAuthorize("hasAuthority('case.read')")
    @Transactional(readOnly=true)
    public Object detail(@PathVariable String id){
        var row=store.one("""
            SELECT c.id,c.customer_id,c.state,c.creator_id,c.amount,c.term_months,c.approved_amount,c.approved_term,
                c.version,c.repayment_method,UNIX_TIMESTAMP(c.created_at)*1000 AS created,CAST(c.details AS CHAR) AS body,CAST(p.terms AS CHAR) AS product
            FROM loan_case c JOIN product_version p ON c.product_id=p.product_id AND c.product_version=p.version
            WHERE c.id=?
            """,id);
        store.scope.requireCustomer(actor(),((Number)row.get("customer_id")).longValue(),"case.read");
        row.put("details",store.read(row.remove("body").toString()));
        row.put("product",store.read(row.get("product").toString()));
        row.put("events",db.queryForList("SELECT * FROM approval_event WHERE case_id=? ORDER BY id",id));
        row.put("risk",db.query("SELECT CAST(evidence AS CHAR) FROM risk_evaluation WHERE case_id=? ORDER BY id DESC LIMIT 1",(rs,i)->store.read(rs.getString(1)),id));
        return row;
    }

    public record Action(@NotBlank String action,@Positive long version,
        @Size(max=500) String note,@Size(max=120) String supplementText,
        @Size(max=120) String rejectReason,boolean confirm,Long assignee,
        @Positive @Digits(integer=16,fraction=2) BigDecimal approvedAmount,@Positive Integer loanTerm) {}

    @PostMapping("/{id}/events")
    public Object transition(@PathVariable String id,@Valid @RequestBody Action e) {
        String permission=switch(e.action) {
            case "提交","撤销","补齐" -> "case.create";
            case "补件","提交复核","流水核验" -> "case.initial";
            case "退回","驳回","复核通过","分派" -> "case.review";
            default -> throw new BusinessException(HttpStatus.BAD_REQUEST,"UNKNOWN_EVENT","动作不存在");
        };
        var who=store.one("SELECT customer_id FROM loan_case WHERE id=?",id);
        long customer=((Number)who.get("customer_id")).longValue();
        store.scope.requireCustomer(actor(),customer,permission);
        return store.write("case.event",List.of(id,e),()->{
            var row=store.one("""
                SELECT c.*,CAST(c.details AS CHAR) AS body,u.frozen,p.active,p.version AS active_version,
                    pv.min_amount,pv.min_term,pv.max_term FROM loan_case c JOIN customer u ON c.customer_id=u.id
                JOIN product p ON p.id=c.product_id JOIN product_version pv
                ON c.product_id=pv.product_id AND c.product_version=pv.version
                WHERE c.id=? FOR UPDATE
                """,id);
            unchanged(((Number)row.get("version")).longValue()==e.version);
            String from=row.get("state").toString(),to=from;
            var data=(com.fasterxml.jackson.databind.node.ObjectNode)store.read(row.get("body").toString());
            String note=Objects.toString(e.note,"").strip();
            if(!permission.equals("case.create")){
                allowed(((Number)row.get("creator_id")).longValue()!=actor());
                allowed("true".equals(db.queryForObject("SELECT JSON_UNQUOTE(JSON_EXTRACT(payload,'$.approvalEnabled')) FROM sys_setting WHERE setting_key='workspace'",String.class)));
                if(!e.action.equals("分派") && data.has("assignee"))allowed(data.get("assignee").asLong()==actor());
                valid(!note.isEmpty(),"请填写操作意见");
            }
            if(Set.of("提交","复核通过","提交复核").contains(e.action))allowed(!Boolean.TRUE.equals(row.get("frozen")));
            if(Set.of("退回","驳回","复核通过").contains(e.action))store.scope.requireIndependentReviewer(actor(),id);
            switch(e.action){
                case "提交" -> {
                    unchanged(from.equals("DRAFT"));
                    unchanged(row.get("active_version").equals(row.get("product_version")));
                    valid(e.confirm && Boolean.TRUE.equals(row.get("active")),"产品不可用或未确认授权");
                    data.put("consent",true);data.put("draft",false);to="INITIAL";
                }
                case "撤销" -> {unchanged(Set.of("DRAFT","INITIAL","SUPPLEMENT").contains(from));to="WITHDRAWN";}
                case "补件" -> {
                    unchanged(from.equals("INITIAL"));
                    valid(e.supplementText!=null && !e.supplementText.isBlank(),"请列出所需材料");
                    data.withArray("missing").add(e.supplementText);
                    note+=" "+e.supplementText;to="SUPPLEMENT";
                }
                case "补齐" -> {
                    unchanged(from.equals("SUPPLEMENT"));
                    valid(e.confirm && db.queryForObject("SELECT COUNT(*) FROM stored_file WHERE case_id=? AND uploaded_at>=(SELECT MAX(created_at) FROM approval_event WHERE case_id=? AND to_state='SUPPLEMENT')",Integer.class,id,id)>0,"请先提交新的补充材料并确认");
                    data.putArray("missing");data.remove("evidence");to="INITIAL";
                }
                case "流水核验" -> {unchanged(from.equals("INITIAL"));data.put("evidence",note);}
                case "分派" -> {
                    unchanged(Set.of("INITIAL","REVIEW").contains(from));
                    valid(e.assignee!=null,"请选择处理人");
                    store.scope.requireCustomer(e.assignee,customer,from.equals("REVIEW")?"case.review":"case.initial");
                    if(from.equals("REVIEW"))store.scope.requireIndependentReviewer(e.assignee,id);
                    data.put("assignee",e.assignee);note+=" #"+e.assignee;
                }
                case "提交复核" -> {
                    unchanged(from.equals("INITIAL"));
                    valid(e.confirm && data.path("missing").isEmpty(),"请先补齐材料并确认");
                    to="REVIEW";
                }
                case "退回" -> {unchanged(from.equals("REVIEW"));to="INITIAL";}
                case "驳回" -> {
                    unchanged(from.equals("REVIEW"));
                    valid(e.rejectReason!=null && !e.rejectReason.isBlank(),"请填写驳回原因");
                    note=e.rejectReason+" "+note;to="REJECTED";
                }
                case "复核通过" -> {
                    unchanged(from.equals("REVIEW"));
                    BigDecimal requested=(BigDecimal)row.get("amount");
                    BigDecimal amount=e.approvedAmount==null?requested:e.approvedAmount;
                    int term=e.loanTerm==null?(Integer)row.get("term_months"):e.loanTerm;
                    valid(e.confirm && amount.compareTo(requested)<=0 && amount.compareTo((BigDecimal)row.get("min_amount"))>=0
                            && term>=(Integer)row.get("min_term") && term<=(Integer)row.get("max_term"),"核准金额、期限或确认信息无效");
                    db.update("UPDATE loan_case SET approved_amount=?,approved_term=? WHERE id=?",amount,term,id);
                    note+=" "+amount.toPlainString()+"/"+term;to="CONTRACT";
                }
                default -> throw new IllegalStateException();
            }
            if(!to.equals(from))data.remove("assignee");
            unchanged(db.update("UPDATE loan_case SET state=?,version=version+1,details=? WHERE id=? AND version=?",
                to,store.json(data),id,e.version)==1);
            if(from.equals("DRAFT") && to.equals("INITIAL"))risk.evaluate(id,true);
            db.update("INSERT INTO approval_event(case_id,actor_id,from_state,to_state,action,note) VALUES(?,?,?,?,?,?)",
                id,actor(),from,to,e.action,note);
            return Map.of("id",id,"version",e.version+1,"state",to);
        });
    }
}
