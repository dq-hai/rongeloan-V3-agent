package cn.rongedai.web;

import cn.rongedai.common.*;
import jakarta.servlet.http.HttpServletRequest;
import org.slf4j.*;
import org.springframework.http.*;
import org.springframework.web.ErrorResponse;
import org.springframework.web.bind.annotation.*;

@RestControllerAdvice
public class ApiAdvice {
    private static final Logger log = LoggerFactory.getLogger(ApiAdvice.class);

    @ExceptionHandler(Exception.class)
    public ResponseEntity<ApiError> error(Exception ex, HttpServletRequest request) {
        int code = 500;
        String type = "INTERNAL_ERROR", message = "服务暂时不可用，请提供请求编号";
        if (ex instanceof BusinessException business) {
            code = business.status.value();
            type = business.key;
            message = business.getMessage();
        } else if (ex instanceof org.springframework.security.access.AccessDeniedException) {
            code = 403;
            type = "FORBIDDEN";
            message = "权限不足";
        } else if (ex instanceof org.springframework.dao.DuplicateKeyException) {
            code = 409;
            type = "DUPLICATE";
            message = "记录已存在";
        } else if (ex instanceof ErrorResponse err && err.getStatusCode().is4xxClientError()) {
            code = err.getStatusCode().value();
            type = "HTTP_" + code;
            message = switch (code) {
                case 404 -> "接口不存在";
                case 405 -> "请求方法不支持";
                case 415 -> "内容类型不支持";
                default -> "请求参数或格式错误";
            };
        } else {
            log.error("Unhandled exception type={}", ex.getClass().getName());
        }
        return ResponseEntity.status(code).body(new ApiError(code, type, message,
            (String) request.getAttribute(RequestLogFilter.HEADER)));
    }
}
