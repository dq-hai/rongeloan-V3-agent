package cn.rongedai.web;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

import cn.rongedai.common.BusinessException;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Positive;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpStatus;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.web.bind.annotation.*;

@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
@Import(ApiContractTest.Probe.class)
class ApiContractTest {
    @Autowired MockMvc client;

    @RestController
    static class Probe {
        record Input(@Positive int amount) {}
        @PostMapping("/probe")
        void probe(@Valid @RequestBody Input data) {
            throw new BusinessException(HttpStatus.CONFLICT, "VERSION_CONFLICT", "版本冲突");
        }
    }

    @Test void health() throws Exception {
        client.perform(get("/api/v3/health").header("X-Request-ID","req-123"))
            .andExpect(status().isOk()).andExpect(jsonPath("$.status").value("ok"))
            .andExpect(header().string("X-Request-ID","req-123"))
            .andExpect(jsonPath("$.requiresAuth").value(true));
        client.perform(get("/actuator/health")).andExpect(status().isOk());
    }

    @Test void contract() throws Exception {
        client.perform(get("/v3/api-docs")).andExpect(status().isOk())
            .andExpect(jsonPath("$.paths['/api/v3/health']").exists());
    }

    @Test void errors() throws Exception {
        client.perform(post("/probe").contentType("application/json").content("{\"amount\":0}")
            .header("X-Request-ID","bad input")).andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.requestId").value(org.hamcrest.Matchers.matchesPattern("[a-f0-9-]{36}")))
            .andExpect(jsonPath("$.code").value(400));
        client.perform(post("/probe").contentType("application/json").content("{\"amount\":10}"))
            .andExpect(status().isConflict()).andExpect(jsonPath("$.error").value("VERSION_CONFLICT"));
        client.perform(get("/unknown")).andExpect(status().isNotFound());
    }

    @Test void origins() throws Exception {
        client.perform(get("/api/v3/health").header("Origin","http://127.0.0.1:5188"))
            .andExpect(header().string("Access-Control-Allow-Credentials","true"));
        client.perform(get("/api/v3/health").header("Origin","https://invalid.example"))
            .andExpect(status().isForbidden());
    }
}
