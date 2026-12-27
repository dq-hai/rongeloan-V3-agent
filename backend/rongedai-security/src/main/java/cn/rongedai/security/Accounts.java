package cn.rongedai.security;

import cn.rongedai.common.*;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.*;
import org.slf4j.MDC;
import org.springframework.boot.ApplicationRunner;
import org.springframework.boot.ApplicationArguments;
import org.springframework.context.annotation.Profile;
import org.springframework.core.env.Environment;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@Profile(SecurityConfig.DB)
public class Accounts implements ApplicationRunner {
    private final JdbcTemplate db;
    private final PasswordEncoder encoder;
    private final Environment env;
    private final SecureRandom random=new SecureRandom();
    Accounts(JdbcTemplate db, PasswordEncoder encoder, Environment env) {
        this.db=db;this.encoder=encoder;this.env=env;
    }
    static BusinessException invalid() {
        return new BusinessException(HttpStatus.UNAUTHORIZED,"INVALID_CREDENTIALS","账号、密码或凭证无效");
    }
    static void require(boolean condition) {
        if (!condition) throw new BusinessException(HttpStatus.BAD_REQUEST,"INVALID_INPUT","请核对输入内容或账号状态");
    }
    String password(String value) {
        require(value!=null && value.length()>=12 && value.getBytes(StandardCharsets.UTF_8).length<=72
            && !value.isBlank());
        return encoder.encode(value);
    }
    void audit(Long actor,String action,Object target,String result) {
        db.update("INSERT INTO audit_log(actor_id,request_id,action,target_id,result) VALUES(?,?,?,?,?)",
            actor,Objects.toString(MDC.get("requestId"),"bootstrap"),action,Objects.toString(target,""),result);
    }
    @Override @Transactional
    public void run(ApplicationArguments args) {
        String pass=env.getProperty("RONG_BOOTSTRAP_PASSWORD");
        if (pass==null || pass.isBlank()) return;
        db.queryForObject("SELECT id FROM department WHERE id=1 FOR UPDATE",Long.class);
        if (db.queryForObject("SELECT COUNT(*) FROM staff_role WHERE role_code='ADMIN'",Integer.class)>0) return;
        String user=env.getRequiredProperty("RONG_BOOTSTRAP_USER");
        require(user.matches("[0-9]{6}"));
        db.update("INSERT INTO staff(username,display_name,password_hash,department_id,status) VALUES(?,?,?,1,'ACTIVE')",
            user,"系统管理员",password(pass));
        db.update("INSERT INTO staff_role SELECT id,'ADMIN' FROM staff WHERE username=?",user);
        audit(null,"bootstrap",null,"OK");
    }
    String register(String name,String pass) {
        String hashed=password(pass);
        for(int i=0;i<10;i++){
            String number=Integer.toString(100000+random.nextInt(900000));
            if (number.equals(env.getProperty("RONG_BOOTSTRAP_USER"))) continue;
            if (db.queryForObject("SELECT COUNT(*) FROM staff WHERE username=?",Integer.class,number)==0){
                db.update("INSERT INTO staff(username,display_name,password_hash) VALUES(?,?,?)",number,name,hashed);
                audit(null,"register",number,"PENDING");
                return number;
            }
        }
        throw new BusinessException(HttpStatus.CONFLICT,"NO_NUMBER","账号分配失败");
    }
    void change(long uid,String value){
        db.update("UPDATE staff SET password_hash=?,failed_attempts=0,locked_until=NULL WHERE id=?",password(value),uid);
    }
}
