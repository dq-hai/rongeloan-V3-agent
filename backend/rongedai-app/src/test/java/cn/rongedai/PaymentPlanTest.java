package cn.rongedai;

import java.math.BigDecimal;
import java.time.LocalDate;
import cn.rongedai.finance.PaymentPlan;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class PaymentPlanTest {
    @Test void centsAndCalendar() {
        for(String method:new String[]{"等额本息","等额本金","先息后本","到期一次性还本付息"})
        for(String pct:new String[]{"0","5.2","12"}) for(int months:new int[]{1,3,12,36}){
            var amount=new BigDecimal("12345.67");
            var result=PaymentPlan.quote(amount,months,method,new BigDecimal(pct),new BigDecimal("0.3"),LocalDate.of(2024,1,31));
            var rows=result.plan();
            assertEquals(months,rows.size());
            assertEquals(new BigDecimal("37.04"),result.fee());
            assertEquals(LocalDate.of(2024,2,29),rows.getFirst().due());
            if(months>1)assertEquals(LocalDate.of(2024,3,31),rows.get(1).due());
            var total=BigDecimal.ZERO;
            for(var row:rows){
                assertTrue(row.principal().signum()>=0);
                assertEquals(row.principal().add(row.interest()),row.total());
                total=total.add(row.principal());
                assertEquals(amount.subtract(total),row.left());
                if(pct.equals("0"))assertEquals(0,row.interest().signum());
                if(row.period()<months && method.equals("先息后本"))assertEquals(0,row.principal().signum());
                if(row.period()<months && method.equals("到期一次性还本付息"))assertEquals(0,row.total().signum());
            }
            assertEquals(amount,total);
        }
    }
    @Test void knownExample(){
        var example=PaymentPlan.quote(new BigDecimal("370000"),12,"等额本息",new BigDecimal("5.2"),new BigDecimal("0.3"),LocalDate.of(2026,1,1));
        assertEquals(new BigDecimal("31708.69"),example.plan().getFirst().total());
        assertEquals(new BigDecimal("5.92"),example.apr());
    }
}
