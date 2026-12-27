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
import cn.rongedai.finance.PaymentPlan;
import org.springframework.stereotype.Service;

@Service
@Profile("db | prod")
class RiskService {
    private final BusinessStore s;
    RiskService(BusinessStore s){this.s=s;}

    List<Rule> rules(int version){
        if(version==0)return List.of();
        return List.of(s.mapper.convertValue(s.read(s.one("SELECT CAST(rules AS CHAR) AS data FROM risk_strategy WHERE version=?",version)
            .get("data").toString()),Rule[].class));
    }
    int published() {
        return s.db.queryForObject("SELECT IFNULL(published,0) FROM strategy_control WHERE id=1",Integer.class);
    }
    Map<Field,BigDecimal> facts(String id) {
        var row=s.one("""
          SELECT c.amount,c.term_months,c.repayment_method,p.rate_pct,p.fee_pct,u.watch,
            CAST(c.details AS CHAR) AS data,
            (SELECT COUNT(*) FROM loan_case l WHERE l.customer_id=c.customer_id AND l.id<>c.id
            AND l.state NOT IN ('DRAFT','SETTLED','WITHDRAWN','REJECTED')) AS others
          FROM loan_case c JOIN product_version p ON p.product_id=c.product_id AND p.version=c.product_version
          JOIN customer u ON u.id=c.customer_id WHERE c.id=?
          """,id);
        var doc=s.read(row.get("data").toString());
        var amount=(BigDecimal)row.get("amount");
        var payment=PaymentPlan.quote(amount,(Integer)row.get("term_months"),(String)row.get("repayment_method"),
            (BigDecimal)row.get("rate_pct"),(BigDecimal)row.get("fee_pct"),LocalDate.now()).plan().getFirst().total();
        BigDecimal income=doc.get("income").decimalValue(), debt=doc.get("debt").decimalValue();
        return Map.of(Field.AMOUNT,amount,Field.MONTHS,doc.get("months").decimalValue(),
            Field.INCOME,income,Field.DEBT,debt,Field.BURDEN_PCT,payment.add(debt).movePointRight(2)
                .divide(income,4,java.math.RoundingMode.HALF_UP),
            Field.WATCH,Boolean.TRUE.equals(row.get("watch"))?BigDecimal.ONE:BigDecimal.ZERO,
            Field.OTHER_OPEN,BigDecimal.valueOf(((Number)row.get("others")).longValue()));
    }
    Report evaluate(String id,boolean capture) {
        int version=published();
        var facts=facts(id);
        if(capture)s.db.update("UPDATE loan_case SET initial_facts=?,strategy_version=? WHERE id=? AND initial_facts IS NULL",
            s.json(facts),version==0?null:version,id);
        var row=s.one("SELECT product_id FROM loan_case WHERE id=?",id);
        var report=RuleEngine.assess(version,rules(version),((Number)row.get("product_id")).longValue(),
            facts,LocalDate.now(ZoneId.of("Asia/Shanghai")));
        if(version!=0)s.db.update("INSERT INTO risk_evaluation(case_id,strategy_version,evidence,actor_id) VALUES(?,?,?,?)",
            id,version,s.json(report),actor());
        return report;
    }
}
