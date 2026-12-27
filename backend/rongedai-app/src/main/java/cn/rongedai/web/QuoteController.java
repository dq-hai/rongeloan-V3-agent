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

import cn.rongedai.finance.PaymentPlan;

@RestController
@Profile("db | prod")
public class QuoteController {
    public record Terms(@NotNull @DecimalMin("0") @DecimalMax("100") @Digits(integer=3,fraction=6) BigDecimal rate,
                        @NotNull @DecimalMin("0") @DecimalMax("99") @Digits(integer=2,fraction=6) BigDecimal fee,
                        @NotBlank String method) {}
    public record Quote(@NotNull @DecimalMin("1") @Digits(integer=16,fraction=2) BigDecimal amount,
                        @Min(1) @Max(600) int term,@Valid @NotNull Terms product, LocalDate start){}
    @PostMapping("/api/v3/quote")
    public PaymentPlan.Result quote(@Valid @RequestBody Quote body){
        valid(ProductController.METHODS.contains(body.product.method),"不支持的还款方式");
        return PaymentPlan.quote(body.amount,body.term,body.product.method,body.product.rate,body.product.fee,
            body.start==null?LocalDate.now(ZoneId.of("Asia/Shanghai")):body.start);
    }
}
