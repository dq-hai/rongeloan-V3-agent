package cn.rongedai.risk;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.*;

/** Deterministic, versioned indicators for staff review. No approval side effects. */
public final class RuleEngine {
    public enum Field { AMOUNT, MONTHS, BURDEN_PCT, DEBT, INCOME, OTHER_OPEN, WATCH }
    public enum Operator {
        LT, LE, EQ, GE, GT;
        public boolean matches(BigDecimal x,BigDecimal y){
            int c=x.compareTo(y);
            return switch(this){case LT->c<0;case LE->c<=0;case EQ->c==0;case GE->c>=0;case GT->c>0;};
        }
    }
    public record Rule(String code,Long product,Field field,Operator op,BigDecimal threshold,
                       int points,LocalDate start,LocalDate end,boolean enabled,String reason) {}
    public record Hit(Rule rule,BigDecimal actual){}
    public record Report(int version,int points,List<Hit> hits,Map<Field,BigDecimal> facts,LocalDate asOf){}
    public static boolean valid(List<Rule> rules){
        if(rules==null || rules.isEmpty() || rules.size()>100)return false;
        var codes=new HashSet<String>();
        for(var r:rules){
            if(r==null || r.code==null || !r.code.matches("[A-Za-z0-9_.-]{1,40}") || !codes.add(r.code)
                || r.field==null || r.op==null || r.threshold==null || r.threshold.signum()<0
                || r.threshold.precision()>24 || Math.abs((long)r.threshold.scale())>10
                || r.points<0 || r.points>100 || r.product!=null && r.product<=0
                || r.start!=null && r.end!=null && r.start.isAfter(r.end)
                || r.reason==null || r.reason.isBlank() || r.reason.length()>160)return false;
        }
        return true;
    }
    public static Report assess(int version,List<Rule> rules,long product,Map<Field,BigDecimal> facts,LocalDate day){
        List<Hit> hits=new ArrayList<>();
        int points=0;
        for(var r:rules){
            if(!r.enabled || r.product!=null && r.product!=product || r.start!=null && day.isBefore(r.start)
                || r.end!=null && day.isAfter(r.end))continue;
            BigDecimal value=Objects.requireNonNull(facts.get(r.field));
            if(r.op.matches(value,r.threshold)){
                hits.add(new Hit(r,value));
                points+=r.points;
            }
        }
        return new Report(version,points,List.copyOf(hits),Map.copyOf(facts),day);
    }
}
