INSERT INTO department(name) VALUES ('总行');
INSERT INTO app_role(code,name,data_scope) VALUES
 ('ADMIN','系统管理员','ALL'),('MANAGER','业务管理员','DEPARTMENT'),
 ('ACCOUNT','客户经理','SELF'),('INITIAL','初审专员','DEPARTMENT'),
 ('REVIEW','复核主管','DEPARTMENT'),('RISK','风控专员','DEPARTMENT'),
 ('POST','贷后专员','DEPARTMENT'),('FINANCE','财务专员','DEPARTMENT'),
 ('AUDIT','审计人员','ALL'),('PRODUCT','产品经理','ALL');

INSERT INTO role_permission(role_code,permission_code) VALUES
 ('ADMIN','staff.manage'),('ADMIN','audit.read'),('ADMIN','settings.write'),
 ('MANAGER','report.read'),('MANAGER','customer.read'),('MANAGER','case.read'),
 ('ACCOUNT','customer.write'),('ACCOUNT','customer.read'),('ACCOUNT','case.create'),('ACCOUNT','case.read'),
 ('INITIAL','customer.read'),('INITIAL','case.initial'),('INITIAL','case.read'),
 ('REVIEW','customer.read'),('REVIEW','case.review'),('REVIEW','case.read'),
 ('RISK','strategy.write'),('RISK','customer.read'),('RISK','risk.write'),('RISK','case.read'),
 ('POST','customer.read'),('POST','collection.write'),('POST','case.read'),
 ('FINANCE','finance.write'),('FINANCE','case.read'),
 ('AUDIT','audit.read'),('AUDIT','report.read'),('AUDIT','case.read'),('PRODUCT','product.write');

INSERT INTO sys_setting(setting_key,payload)
VALUES ('workspace',JSON_OBJECT('approvalEnabled',false,'defaultPageSize',20));
