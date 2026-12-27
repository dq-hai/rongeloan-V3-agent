package cn.rongedai.web;

import java.util.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.servlet.config.annotation.*;

@Configuration
public class WebConfig implements WebMvcConfigurer {
    private final String[] origins;
    public WebConfig(@Value("${rong.origins}") String raw) {
        origins = Arrays.stream(raw.split(",")).map(String::strip)
            .filter(s -> !s.isEmpty()).toArray(String[]::new);
        if (Arrays.stream(origins).anyMatch(s -> s.contains("*"))) {
            throw new IllegalArgumentException("Configure explicit CORS origins");
        }
    }

    @Override public void addCorsMappings(CorsRegistry registry) {
        if (origins.length == 0) return;
        registry.addMapping("/api/v3/**").allowedOrigins(origins)
            .allowedHeaders("Content-Type", "X-Request-ID", "Authorization", "X-Lab")
            .exposedHeaders("X-Request-ID").allowedMethods("GET", "POST", "PUT", "PATCH", "DELETE")
            .allowCredentials(true);
    }
}
