package cn.rongedai.common;

import org.springframework.http.HttpStatus;

public final class BusinessException extends RuntimeException {
    public final HttpStatus status;
    public final String key;

    public BusinessException(HttpStatus status, String key, String publicMessage) {
        super(publicMessage);
        if (!status.isError()) throw new IllegalArgumentException("Expected an error status");
        this.status = status;
        this.key = key;
    }
}
