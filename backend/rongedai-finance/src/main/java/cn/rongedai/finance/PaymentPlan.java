package cn.rongedai.finance;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.*;
import static java.math.BigDecimal.*;
import static java.math.RoundingMode.HALF_UP;
import static java.math.MathContext.DECIMAL128;

public final class PaymentPlan {
    private PaymentPlan(){}
    public record Row(int period,LocalDate due,BigDecimal principal,BigDecimal interest,BigDecimal total,BigDecimal left){}
    public record Result(List<Row> plan,BigDecimal fee,BigDecimal interest,BigDecimal apr){}

    public static Result quote(BigDecimal amount,int months,String method,BigDecimal rate,BigDecimal feePct,LocalDate date) {
        if (amount.signum()<=0 || months<1 || months>600 || rate.signum()<0 || feePct.signum()<0 ||
            feePct.compareTo(valueOf(100))>=0) throw new IllegalArgumentException("Invalid terms");
        var monthly=rate.divide(valueOf(1200),DECIMAL128);
        var equal=amount.divide(valueOf(months),2,HALF_UP);
        var factor=ONE.add(monthly).pow(months,DECIMAL128);
        var payment=monthly.signum()==0?equal:amount.multiply(monthly).multiply(factor)
            .divide(factor.subtract(ONE),2,HALF_UP);
        var balance=amount.setScale(2);
        var interest=ZERO.setScale(2);
        var fee=amount.multiply(feePct).movePointLeft(2).setScale(2,HALF_UP);
        if (fee.compareTo(amount)>=0)throw new IllegalArgumentException("Invalid fee");
        List<Row> plan=new ArrayList<>();
        for(int period=1;period<=months;period++){
            boolean end=period==months;
            var part=balance.multiply(monthly).setScale(2,HALF_UP);
            var principal=switch(method) {
                case "等额本金" -> equal;
                case "等额本息" -> payment.subtract(part).max(ZERO);
                case "先息后本" -> ZERO;
                case "到期一次性还本付息" -> {
                    part=end?amount.multiply(monthly).multiply(valueOf(months)).setScale(2,HALF_UP):ZERO.setScale(2);
                    yield ZERO;
                }
                default -> throw new IllegalArgumentException("Unknown repayment method");
            };
            principal=(end?balance:principal.min(balance)).setScale(2);
            balance=balance.subtract(principal);
            interest=interest.add(part);
            plan.add(new Row(period,date.plusMonths(period),principal,part,principal.add(part),balance));
        }
        // APR is a displayed estimate; monetary values above use fixed-point arithmetic.
        double lo=0,hi=1,net=amount.subtract(fee).doubleValue();
        while(presentValue(plan,hi)>net)hi*=2;
        for(int i=0;i<80;i++) {
            double mid=(lo+hi)/2;
            if(presentValue(plan,mid)>net)lo=mid;else hi=mid;
        }
        return new Result(List.copyOf(plan),fee,interest,valueOf((Math.pow(1+lo,12)-1)*100).setScale(2,HALF_UP));
    }
    private static double presentValue(List<Row> rows,double rate){
        double pv=0;
        for(int i=rows.size()-1;i>=0;i--)pv=(pv+rows.get(i).total.doubleValue())/(1+rate);
        return pv;
    }
}
