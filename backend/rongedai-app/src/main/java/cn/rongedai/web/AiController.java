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

import org.springframework.beans.factory.annotation.Value;
import org.springframework.web.multipart.MultipartFile;
import jakarta.servlet.http.HttpServletRequest;
import java.net.URI;
import java.net.http.*;
import java.io.IOException;

@RestController
@Profile("db | prod")
public class AiController {
    private final BusinessStore s;
    private final AgentActionController actions;
    private final String key;
    private final String base;
    private final HttpClient client=HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1).connectTimeout(Duration.ofSeconds(3))
        .followRedirects(HttpClient.Redirect.NEVER).build();

    AiController(BusinessStore s,AgentActionController actions,@Value("${RONG_AI_KEY:}") String key,
        @Value("${RONG_AI_URL:http://127.0.0.1:8001}") String base){
        this.s=s;this.actions=actions;this.key=key;this.base=base;
        var uri=URI.create(base);
        if(!"https".equals(uri.getScheme()) && !("http".equals(uri.getScheme()) &&
            Set.of("127.0.0.1","localhost").contains(uri.getHost())))throw new IllegalArgumentException("Invalid AI address");
    }
    private Object invoke(String path,byte[] body,String token){
        if(key.length()<32)throw new BusinessException(HttpStatus.SERVICE_UNAVAILABLE,"AI_DISABLED","智能服务未配置");
        var request=HttpRequest.newBuilder(URI.create(base+"/internal/"+path))
            .timeout(Duration.ofSeconds(75)).header("X-Service-Key",key)
            .header("Content-Type",token==null?"application/octet-stream":"application/json");
        if(token!=null)request.header("Authorization",token);
        try{
            var r=client.send(request.POST(HttpRequest.BodyPublishers.ofByteArray(body)).build(),HttpResponse.BodyHandlers.ofString());
            if(r.statusCode()!=200){
                var status=Set.of(401,403,404,413,422,429).contains(r.statusCode())?HttpStatus.valueOf(r.statusCode()):HttpStatus.SERVICE_UNAVAILABLE;
                throw new BusinessException(status,"AI_QUERY","查询失败，请核对权限、材料或申请编号");
            }
            return s.read(r.body());
        }catch(IOException e){
            throw new BusinessException(HttpStatus.SERVICE_UNAVAILABLE,"AI_DOWN","智能服务暂不可用");
        }catch(InterruptedException e){
            Thread.currentThread().interrupt();
            throw new BusinessException(HttpStatus.SERVICE_UNAVAILABLE,"AI_INTERRUPTED","查询中断");
        }
    }
    @PostMapping("/api/v3/ask")
    public Object ask(@RequestBody JsonNode input,HttpServletRequest request){
        valid(input.toString().length()<5000,"查询过长");
        var result=(JsonNode)invoke("ask",input.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8),request.getHeader("Authorization"));
        if(result.hasNonNull("proposal"))actions.prepare((com.fasterxml.jackson.databind.node.ObjectNode)result);
        if(result.hasNonNull("report") && result.path("facts").path("申请版本").asLong()>0) {
            String id=UUID.randomUUID().toString();
            s.db.update("INSERT INTO agent_report(id,case_id,case_version,author,digest) VALUES(?,?,?,?,?)",
                id,result.path("ref").asText(),result.path("facts").path("申请版本").asLong(),actor(),
                sha(s.json(result.path("report")).getBytes(java.nio.charset.StandardCharsets.UTF_8)));
            ((com.fasterxml.jackson.databind.node.ObjectNode)result).put("reportId",id);
        }
        s.db.update("INSERT INTO audit_log(actor_id,request_id,action,target_id,result,details) VALUES(?,?,?,?,'OK',?)",
            actor(),org.slf4j.MDC.get("requestId"),"agent."+result.path("tool").asText(),result.path("action").path("id").asText(result.path("ref").asText()),
            s.json(Map.of("steps",result.path("steps"),"reportId",result.path("reportId").asText(""),"source",result.path("source"),"ms",result.path("ms"))));
        return result;
    }
    public record Check(@NotNull UUID id,@NotNull @Pattern(regexp="CHECKED|RETURNED") String decision) {}

    @PostMapping("/api/v3/agent/check")
    @PreAuthorize("hasAuthority('case.read') and hasAuthority('customer.read')")
    @Transactional
    public Object checkReport(@Valid @RequestBody Check input){
        return s.write("report."+input.decision,input,()->{
            String id=input.id.toString();
            var row=s.one("""
                SELECT l.customer_id,l.version,r.case_version FROM agent_report r
                JOIN loan_case l ON l.id=r.case_id WHERE r.id=? AND r.author=? FOR UPDATE
                """,id,actor());
            s.scope.requireCustomer(actor(),((Number)row.get("customer_id")).longValue(),"case.read");
            unchanged(row.get("version").equals(row.get("case_version")));
            unchanged(s.db.update("UPDATE agent_report SET status=?,reviewed_at=UTC_TIMESTAMP(3) WHERE id=? AND status='PENDING'",
                input.decision,id)==1);
            return Map.of("id",id,"decision",input.decision);
        });
    }

    @PostMapping("/api/v3/ocr")
    @PreAuthorize("hasAuthority('customer.read')")
    public Object ocr(@RequestParam MultipartFile file) throws IOException {
        return invoke("ocr",file.getBytes(),null);
    }

    @GetMapping("/api/v3/reports/summary")
    @PreAuthorize("hasAnyAuthority('case.read','report.read')")
    @Transactional(readOnly=true)
    public Object summary(){
        String filter="""
            FROM loan_case l JOIN customer c ON c.id=l.customer_id
            WHERE EXISTS(SELECT 1 FROM staff a JOIN staff_role sr ON sr.staff_id=a.id JOIN app_role r ON sr.role_code=r.code
              JOIN role_permission p ON p.role_code=r.code
              WHERE a.id=? AND p.permission_code IN ('report.read','case.read')
                AND (r.data_scope='ALL' OR (c.department_id=a.department_id AND (r.data_scope='DEPARTMENT' OR c.owner_id=a.id))))
            """;
        String open="l.state IN ('INITIAL','SUPPLEMENT','REVIEW','CONTRACT','FUNDING')";
        var stats=s.one("SELECT COUNT(*) total,COALESCE(SUM(l.amount),0) amount,COALESCE(SUM("+open+"),0) AS open "+filter,actor());
        // One row per funded case. Joining installments to the ledger would multiply disbursements.
        String loans="""
            SELECT COUNT(*) AS fundedCount,
                   COUNT(DISTINCT l.customer_id) AS borrowerCount,
                   COUNT(DISTINCT IF(l.state='ACTIVE',l.customer_id,NULL)) AS activeBorrowers,
                   COUNT(IF(l.state='ACTIVE',1,NULL)) AS activeCount,
                   COUNT(IF(l.state='SETTLED',1,NULL)) AS settledCount,
                   COALESCE(SUM((SELECT SUM(e.amount) FROM ledger_entry e
                       WHERE e.case_id=l.id AND e.kind='DISBURSE')),0) AS fundedAmount,
                   COALESCE(SUM(IF(l.state='ACTIVE',(SELECT SUM(i.principal-i.paid_principal)
                       FROM installment i WHERE i.case_id=l.id),0)),0) AS remainingPrincipal,
                   COUNT(IF(l.state='ACTIVE' AND EXISTS(SELECT 1 FROM installment i
                       WHERE i.case_id=l.id AND i.due_date<? AND i.principal+i.interest>i.paid_principal+i.paid_interest),1,NULL)) AS overdueCount
            """;
        var today=LocalDate.now(ZoneId.of("Asia/Shanghai"));
        stats.putAll(s.one(loans+filter+" AND l.funded_at IS NOT NULL AND l.state IN ('ACTIVE','SETTLED')",today,actor()));
        stats.put("ids",s.db.queryForList("SELECT l.id "+filter+" AND "+open+" ORDER BY l.created_at DESC LIMIT 5",String.class,actor()));
        stats.put("days",s.db.queryForList("""
            SELECT FLOOR((UNIX_TIMESTAMP(l.created_at)+28800)/86400) AS dayIndex,COUNT(*) AS quantity,
                SUM(l.amount) AS volume
            """+filter+" AND l.created_at>=CURRENT_TIMESTAMP-INTERVAL 62 DAY GROUP BY dayIndex ORDER BY dayIndex",actor()));
        stats.put("today",today);
        return stats;
    }
}
