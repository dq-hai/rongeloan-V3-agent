package cn.rongedai.security;

import com.fasterxml.jackson.databind.ObjectMapper;
import cn.rongedai.common.*;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.util.Base64;
import javax.crypto.spec.SecretKeySpec;
import com.nimbusds.jose.jwk.source.ImmutableSecret;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.*;
import org.springframework.security.config.annotation.method.configuration.EnableMethodSecurity;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.config.Customizer;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.oauth2.jwt.*;
import org.springframework.security.web.SecurityFilterChain;

@Configuration
@EnableMethodSecurity
public class SecurityConfig {
    static final String DB = "db | prod";
    @Bean BCryptPasswordEncoder passwords() { return new BCryptPasswordEncoder(12); }

    @Bean @Profile("!db & !prod")
    SecurityFilterChain demo(HttpSecurity http) throws Exception {
        // No business controllers or database are enabled in this profile.
        return base(http).authorizeHttpRequests(a -> a.anyRequest().permitAll()).build();
    }

    @Bean @Profile(DB)
    SecretKeySpec signingKey(@Value("${RONG_JWT_SECRET}") String value) {
        byte[] key = Base64.getDecoder().decode(value);
        if (key.length < 32) throw new IllegalArgumentException("RONG_JWT_SECRET must contain 32 random bytes or more");
        return new SecretKeySpec(key, "HmacSHA256");
    }
    @Bean @Profile(DB)
    JwtEncoder encoder(SecretKeySpec key) {return new NimbusJwtEncoder(new ImmutableSecret<>(key));}
    @Bean @Profile(DB)
    JwtDecoder decoder(SecretKeySpec key) {
        var decoder = NimbusJwtDecoder.withSecretKey(key).build();
        decoder.setJwtValidator(JwtValidators.createDefaultWithIssuer("rongedai"));
        return decoder;
    }

    private HttpSecurity base(HttpSecurity http) throws Exception {
        return http.sessionManagement(s -> s.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
            .csrf(c -> c.disable()).cors(Customizer.withDefaults())
            .requestCache(c -> c.disable()).httpBasic(c -> c.disable()).formLogin(c -> c.disable())
            .logout(c -> c.disable());
    }
    static void reject(HttpServletRequest req, HttpServletResponse res, int code) throws IOException {
        res.setStatus(code);
        res.setContentType("application/json;charset=UTF-8");
        new ObjectMapper().writeValue(res.getOutputStream(),new ApiError(code,"HTTP_"+code,
            code==401 ? "请重新登录" : code==429 ? "请求过于频繁" : "无权执行此操作",
            (String)req.getAttribute(RequestLogFilter.HEADER)));
    }

    @Bean @Profile(DB)
    SecurityFilterChain api(HttpSecurity http, SessionService sessions) throws Exception {
        return base(http).authorizeHttpRequests(a -> a
                .requestMatchers("/internal/metrics","/api/v3/health","/actuator/health","/api/v3/identity/admin/login",
                    "/api/v3/identity/auth/register","/api/v3/identity/auth/reset-password",
                    "/api/v3/identity/refresh","/v3/api-docs/**","/swagger-ui/**","/swagger-ui.html").permitAll()
                .anyRequest().authenticated())
            .oauth2ResourceServer(o -> o.jwt(j -> j.jwtAuthenticationConverter(sessions::authenticate))
                .authenticationEntryPoint((r,s,e)->reject(r,s,401)))
            .exceptionHandling(e -> e.authenticationEntryPoint((r,s,x)->reject(r,s,401))
                .accessDeniedHandler((r,s,x)->reject(r,s,403)))
            .addFilterBefore(new TrafficLimit(), org.springframework.security.oauth2.server.resource.web.authentication.BearerTokenAuthenticationFilter.class)
            .build();
    }
}
