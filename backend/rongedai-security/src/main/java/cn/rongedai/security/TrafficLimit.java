package cn.rongedai.security;

import jakarta.servlet.*;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.util.HashMap;
import java.util.Map;
import org.springframework.web.filter.OncePerRequestFilter;

final class TrafficLimit extends OncePerRequestFilter {
    private final Map<String,Integer> requests = new HashMap<>();
    private long minute;
    private synchronized boolean allowed(String key,int max) {
        long now = System.currentTimeMillis()/60000;
        if (minute!=now) { minute=now; requests.clear(); }
        if (requests.size()>=50000 && !requests.containsKey(key)) return false;
        return requests.merge(key,1,Integer::sum)<=max;
    }
    @Override protected void doFilterInternal(HttpServletRequest req,HttpServletResponse res,
                                              FilterChain chain) throws IOException,ServletException {
        var ip = req.getRemoteAddr();
        boolean identityWrite = req.getRequestURI().startsWith("/api/v3/identity/") && "POST".equals(req.getMethod());
        if (!allowed(ip,600) || (identityWrite && !allowed("auth:"+ip,40))) {
            res.setHeader("Retry-After","60");
            SecurityConfig.reject(req,res,429);
            return;
        }
        chain.doFilter(req,res);
    }
}
