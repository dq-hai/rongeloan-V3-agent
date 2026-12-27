package cn.rongedai;

import cn.rongedai.risk.RuleEngine;
import cn.rongedai.risk.RuleEngine.*;
import static org.junit.jupiter.api.Assertions.*;
import org.junit.jupiter.api.Test;
import java.time.LocalDate;
import java.math.BigDecimal;
import java.util.*;

class RuleEngineTest {
    @Test void inclusiveLimitsAndEligibility(){
        var day=LocalDate.of(2026,1,1);
        var rule=new Rule("check",1L,Field.AMOUNT,Operator.GE,BigDecimal.TEN,8,day,day,true,"test");
        var inputs=Map.of(Field.AMOUNT,new BigDecimal("10.00"));
        var rules=List.of(rule);
        assertTrue(RuleEngine.valid(rules));
        assertFalse(RuleEngine.valid(List.of(rule,rule)));
        assertEquals(8,RuleEngine.assess(2,rules,1,inputs,day).points());
        assertEquals(0,RuleEngine.assess(2,rules,2,inputs,day).points());
        assertEquals(0,RuleEngine.assess(2,rules,1,inputs,day.plusDays(1)).points());
        for(Operator op:Operator.values()){
            assertEquals(Set.of(Operator.GE,Operator.LE,Operator.EQ).contains(op),op.matches(BigDecimal.ONE,BigDecimal.ONE));
        }
    }
}
