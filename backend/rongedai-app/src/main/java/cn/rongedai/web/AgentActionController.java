package cn.rongedai.web;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.time.*;
import java.util.*;
import org.slf4j.MDC;
import org.springframework.context.annotation.Profile;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import static cn.rongedai.web.BusinessStore.*;

/** Only business services may issue previews. The client can submit a decision, never a patch. */
@RestController
@Profile("db | prod")
@Transactional
public class AgentActionController {
    private final BusinessStore s;
    private static final Map<String,String> RIGHTS=Map.of("PRODUCT","product.write","PROFILE","customer.write",
        "FOLLOW","collection.write","ANNOUNCE","settings.write");
    private static final Map<String,String> LABELS=Map.of("city","城市","shop","商户名称","occupation","职业",
        "active","销售状态","follow","新增跟进 · 下次联系","announcement","公告");
    private static final Map<String,Integer> LIMITS=Map.of("city",30,"shop",64,"occupation",40,
        "active",3,"follow",500,"announcement",500);

    AgentActionController(BusinessStore s){this.s=s;}

    private void authorize(String kind){
        String right=RIGHTS.get(kind);
        allowed(right!=null && SecurityContextHolder.getContext().getAuthentication().getAuthorities()
            .stream().anyMatch(a->right.equals(a.getAuthority())));
    }

    public void prepare(ObjectNode result){
        JsonNode plan=result.remove("proposal");
        String kind=plan.path("kind").asText();
        authorize(kind);
        var cards=process(plan,false);
        String id=UUID.randomUUID().toString();
        long now=System.currentTimeMillis(),expires=now+300000;
        s.db.update("DELETE FROM agent_action WHERE status='PENDING' AND expires<?",now);
        s.db.update("INSERT INTO agent_action(id,author,kind,payload,expires,status) VALUES(?,?,?,?,?,'PENDING')",
            id,actor(),kind,s.json(plan),expires);
        result.set("action",s.mapper.valueToTree(Map.of("id",id,"kind",kind,"expiresAt",expires,"items",cards)));
    }

    @PostMapping("/api/v3/agent/actions")
    public Object decide(@RequestBody JsonNode input){
        String id=input.path("id").asText(),decision=input.path("decision").asText();
        valid(input.isObject() && input.size()==2 && id.matches("[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
            && Set.of("CONFIRM","CANCEL").contains(decision),"必须使用有效的预览编号和决定");
        var row=s.one("""
            SELECT kind,status,expires,CAST(payload AS CHAR) AS body,CAST(receipt AS CHAR) AS response
            FROM agent_action WHERE id=? AND author=? FOR UPDATE
            """,id,actor());
        String kind=row.get("kind").toString();
        authorize(kind);
        boolean apply="CONFIRM".equals(decision);
        String status=apply?"EXECUTED":"CANCELLED";
        if(!"PENDING".equals(row.get("status"))){
            unchanged(status.equals(row.get("status")));
            return ((ObjectNode)s.read(row.get("response").toString())).put("duplicate",true);
        }
        String op=(apply && "PRODUCT".equals(kind)?"product.agent.":"agent.")+kind+"."+decision;
        return s.write(op,List.of(id,decision),()->{
            unchanged(number(row,"expires")>System.currentTimeMillis());
            JsonNode plan=s.read(row.get("body").toString());
            unchanged(kind.equals(plan.path("kind").asText()));
            int count=apply?process(plan,true).size():0;
            var receipt=Map.<String,Object>of("id",id,"status",status,"count",count,"requestId",MDC.get("requestId"));
            s.db.update("UPDATE agent_action SET status=?,payload=NULL,receipt=? WHERE id=?",status,s.json(receipt),id);
            return receipt;
        });
    }

    private static long number(Map<String,Object> row,String key){return ((Number)row.get(key)).longValue();}
    private ObjectNode body(Map<String,Object> row){return (ObjectNode)s.read(row.get("body").toString());}

    private List<Map<String,Object>> process(JsonNode plan,boolean apply){
        String kind=plan.path("kind").asText();
        JsonNode items=plan.path("items");
        valid(items.isArray() && !items.isEmpty() && items.size()<=("PRODUCT".equals(kind)?20:1),"操作范围无效");
        var targets=new HashSet<String>();
        var cards=new ArrayList<Map<String,Object>>();
        String lock=apply?" FOR UPDATE":"";
        for(JsonNode item:items){
            String target=item.path("target").asText(),field=item.path("field").asText(),value=item.path("value").asText();
            long version=item.path("version").asLong(-1);
            valid(targets.add(target) && version>0 && item.path("value").isTextual() && !value.isBlank()
                && value.length()<=LIMITS.getOrDefault(field,0) && value.chars().noneMatch(Character::isISOControl),"操作字段无效");
            String label,before,after=value;
            switch(kind){
                case "PRODUCT" -> {
                    valid(target.matches("[1-9][0-9]{0,17}") && "active".equals(field)
                        && Set.of("ON","OFF").contains(value),"产品状态无效");
                    long id=Long.parseLong(target);
                    var row=s.one("""
                        SELECT p.version,CAST(v.terms AS CHAR) AS body FROM product p JOIN product_version v
                        ON v.product_id=p.id AND v.version=p.version WHERE p.id=? AND p.archived=0
                        """+lock,id);
                    var doc=body(row);
                    boolean on="ON".equals(value);
                    unchanged(number(row,"version")==version && doc.path("active").asBoolean()!=on
                        && !(on && doc.path("upcoming").asBoolean()));
                    label=doc.path("name").asText()+" · 年利率 "+doc.path("rate").asText()+"%";
                    before=on?"下架":"在售";
                    after=on?"在售":"下架";
                    if(apply)ProductController.persist(s,id,s.mapper.convertValue(
                        doc.put("active",on).put("version",version),ProductController.Product.class));
                }
                case "PROFILE" -> {
                    valid(target.matches("[1-9][0-9]{0,17}") && Set.of("city","occupation","shop").contains(field),"客户字段未开放");
                    long id=Long.parseLong(target);
                    s.scope.requireCustomer(actor(),id,"customer.write");
                    var row=s.one("""
                        SELECT c.version,c.name,c.code,CAST(d.profile AS CHAR) AS body FROM customer c
                        JOIN customer_detail d ON c.id=d.customer_id WHERE c.id=?
                        """+lock,id);
                    unchanged(number(row,"version")==version);
                    var doc=body(row);
                    label=row.get("name")+" · "+row.get("code");
                    before=doc.path(field).asText("");
                    if(apply){
                        String json=s.json(doc.put(field,value).put("version",version+1));
                        unchanged(s.db.update("UPDATE customer SET version=version+1 WHERE id=? AND version=?",id,version)==1);
                        unchanged(s.db.update("UPDATE customer_detail SET profile=? WHERE customer_id=?",json,id)==1);
                        s.db.update("INSERT INTO customer_revision(customer_id,version,actor_id,profile) VALUES(?,?,?,?)",
                            id,version+1,actor(),json);
                    }
                }
                case "ANNOUNCE" -> {
                    valid("workspace".equals(target) && "announcement".equals(field),"设置项未开放");
                    var row=s.one("SELECT version,CAST(payload AS CHAR) AS body FROM sys_setting WHERE setting_key='workspace'"+lock);
                    unchanged(number(row,"version")==version);
                    var doc=body(row);
                    label="工作台";
                    before=doc.path(field).asText("");
                    if(apply)unchanged(s.db.update("""
                        UPDATE sys_setting SET payload=?,version=version+1 WHERE setting_key='workspace' AND version=?
                        """,s.json(doc.put(field,value).put("version",version+1)),version)==1);
                }
                case "FOLLOW" -> {
                    valid(target.matches("RE[0-9a-fA-F]{5,40}") && "follow".equals(field),"申请编号无效");
                    var row=s.one("SELECT customer_id,version,state FROM loan_case WHERE id=?"+lock,target);
                    s.scope.requireCustomer(actor(),number(row,"customer_id"),"collection.write");
                    unchanged("ACTIVE".equals(row.get("state")) && number(row,"version")==version);
                    var tasks=s.db.queryForList("SELECT version,assignee,promised_on,next_contact FROM collection_task WHERE case_id=?"+lock,target);
                    var task=tasks.isEmpty()?null:tasks.getFirst();
                    if(task!=null)allowed(number(task,"assignee")==actor());
                    long taskVersion=task==null?0:number(task,"version");
                    if(apply)unchanged(taskVersion==item.path("taskVersion").asLong(-1));
                    else ((ObjectNode)item).put("taskVersion",taskVersion);
                    LocalDate day;
                    try{day=LocalDate.parse(item.path("nextContact").asText());}
                    catch(DateTimeException e){valid(false,"联系日期无效");throw e;}
                    valid(!day.isBefore(LocalDate.now(ZoneId.of("Asia/Shanghai"))),"下次联系不能早于今天");
                    label="贷后跟进";
                    before="原定联系 "+(task==null?"未设置":task.get("next_contact"));
                    after=value+" · "+day;
                    if(apply){
                        var promised=task==null?null:task.get("promised_on");
                        var f=new CollectionController.Follow(null,value,day,
                            promised==null?null:LocalDate.parse(promised.toString()),taskVersion);
                        CollectionController.persist(s,target,f,actor(),false);
                    }
                }
                default -> throw new IllegalArgumentException("Unsupported action");
            }
            valid(!before.equals(after),"新值与原值相同");
            cards.add(Map.of("target",target,"version",version,"label",label,"field",LABELS.get(field),
                "before",before,"after",after));
            if(apply)s.db.update("""
                INSERT INTO audit_log(actor_id,request_id,action,target_id,result,details) VALUES(?,?,?,?,'OK',?)
                """,actor(),MDC.get("requestId"),"agent.change."+field,target,s.json(Map.of("version",version)));
        }
        return cards;
    }
}
