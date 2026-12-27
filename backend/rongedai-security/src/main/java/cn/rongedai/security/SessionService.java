package cn.rongedai.security;

import java.nio.charset.StandardCharsets;
import java.security.*;
import java.time.Instant;
import java.util.*;
import org.springframework.context.annotation.Profile;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.authentication.BadCredentialsException;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.*;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.stereotype.Service;

@Service
@Profile(SecurityConfig.DB)
public class SessionService {
    private final JdbcTemplate db;
    private final JwtEncoder encoder;
    private static final SecureRandom RNG = new SecureRandom();

    SessionService(JdbcTemplate db,JwtEncoder encoder) {
        this.db=db;
        this.encoder=encoder;
    }
    static String random() {
        byte[] b = new byte[32];
        RNG.nextBytes(b);
        return Base64.getUrlEncoder().withoutPadding().encodeToString(b);
    }
    static String hash(String value) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException e) {throw new IllegalStateException(e);}
    }

    JwtAuthenticationToken authenticate(Jwt jwt) {
        String sid=jwt.getClaimAsString("sid");
        long uid=Long.parseLong(jwt.getSubject());
        if (jwt.getExpiresAt()==null || !jwt.getExpiresAt().isAfter(Instant.now()) ||
            db.queryForObject("""
                SELECT COUNT(*) FROM login_session s JOIN staff u ON u.id=s.staff_id
                WHERE s.id=? AND s.staff_id=? AND s.revoked_at IS NULL AND s.expires_at>UTC_TIMESTAMP(3)
                AND u.status='ACTIVE' AND u.auth_version=?
                """,Integer.class,sid,uid,jwt.getClaimAsString("version"))!=1)
            throw new BadCredentialsException("Expired session");
        var authorities=db.query("""
            SELECT DISTINCT p.permission_code FROM role_permission p
            JOIN staff_role r ON r.role_code=p.role_code WHERE r.staff_id=?
            """,(rs,i)->new SimpleGrantedAuthority(rs.getString(1)),uid);
        return new JwtAuthenticationToken(jwt,authorities,Long.toString(uid));
    }

    Map<String,Object> issue(long uid) {
        String sid=UUID.randomUUID().toString(), refresh=random();
        db.update("INSERT INTO login_session(id,staff_id,refresh_hash,expires_at) VALUES (?,?,?,UTC_TIMESTAMP(3)+INTERVAL 7 DAY)",
            sid,uid,hash(refresh));
        String version=db.queryForObject("SELECT auth_version FROM staff WHERE id=?",String.class,uid);
        Instant now=Instant.now();
        var claims=JwtClaimsSet.builder().issuer("rongedai").subject(Long.toString(uid)).issuedAt(now)
            .expiresAt(now.plusSeconds(900)).claim("sid",sid).claim("version",version).build();
        String token=encoder.encode(JwtEncoderParameters.from(JwsHeader.with(MacAlgorithm.HS256).build(),claims)).getTokenValue();
        var profile=db.queryForMap("SELECT id,username AS userName,display_name AS name,created_at AS createdAt FROM staff WHERE id=?",uid);
        profile.put("roles",db.queryForList("SELECT role_code FROM staff_role WHERE staff_id=?",String.class,uid));
        return Map.of("token",token,"refreshToken",refresh,"expiresIn",900,"user",profile);
    }
    void revokeAll(long uid) {
        db.update("UPDATE staff SET auth_version=auth_version+1 WHERE id=?",uid);
        db.update("UPDATE login_session SET revoked_at=UTC_TIMESTAMP(3) WHERE staff_id=? AND revoked_at IS NULL",uid);
        db.update("DELETE FROM password_reset WHERE staff_id=?",uid);
    }
}
