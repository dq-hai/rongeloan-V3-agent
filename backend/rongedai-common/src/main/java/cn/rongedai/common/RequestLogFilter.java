package cn.rongedai.common;

import jakarta.servlet.*;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.util.UUID;
import java.util.regex.Pattern;
import org.slf4j.*;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

@Component
@Order(Ordered.HIGHEST_PRECEDENCE)
public class RequestLogFilter extends OncePerRequestFilter {
    private static final Logger log = LoggerFactory.getLogger(RequestLogFilter.class);
    private static final Pattern ID = Pattern.compile("[a-zA-Z0-9._-]{1,64}");
    public static final String HEADER = "X-Request-ID";

    @Override protected void doFilterInternal(HttpServletRequest req, HttpServletResponse res,
            FilterChain next) throws IOException, ServletException {
        String raw = req.getHeader(HEADER);
        String id = raw != null && ID.matcher(raw).matches() ? raw : UUID.randomUUID().toString();
        req.setAttribute(HEADER, id);
        res.setHeader(HEADER, id);
        long start = System.nanoTime();
        try (var ignored = MDC.putCloseable("requestId", id)) {
            try {
                next.doFilter(req, res);
            } finally {
                // No credentials, body, raw path, query string or customer identifiers.
                log.atInfo().addKeyValue("status", res.getStatus())
                    .addKeyValue("durationMs", (System.nanoTime() - start) / 1_000_000)
                    .addKeyValue("method", req.getMethod()).log("http_request");
            }
        }
    }
}
