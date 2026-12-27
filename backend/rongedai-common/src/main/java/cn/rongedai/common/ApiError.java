package cn.rongedai.common;

public record ApiError(int code, String error, String message, String requestId) {}
