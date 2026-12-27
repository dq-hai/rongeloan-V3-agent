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

import java.io.IOException;
import java.nio.file.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.ResponseEntity;
import org.springframework.transaction.support.*;
import org.springframework.web.multipart.MultipartFile;

@RestController
@Profile("db | prod")
@Transactional
@RequestMapping("/api/v3/customers/{customer}/materials")
public class MaterialController {
    private final Path root;
    private final BusinessStore store;

    MaterialController(BusinessStore store,@Value("${RONG_FILES:.local/materials}") String path){
        this.root=Path.of(path).toAbsolutePath().normalize();this.store=store;
    }
    private Path file(String key){
        return root.resolve(UUID.fromString(key).toString());
    }
    @PostMapping
    @PreAuthorize("hasAuthority('customer.write')")
    public Object upload(@PathVariable long customer,@RequestParam MultipartFile file,
                         @RequestParam(required=false) String caseId) throws IOException {
        store.scope.requireCustomer(actor(),customer,"customer.write");
        if(caseId!=null) store.one("SELECT id FROM loan_case WHERE id=? AND customer_id=?",caseId,customer);
        valid(file.getSize()>=8 && file.getSize()<=5*1024*1024,"文件大小无效");
        byte[] data=file.getBytes();
        String type=Arrays.equals(Arrays.copyOf(data,5),new byte[]{37,80,68,70,45})?"application/pdf":
            Arrays.equals(Arrays.copyOf(data,8),new byte[]{-119,80,78,71,13,10,26,10})?"image/png":
            data[0]==-1 && data[1]==-40 && data[2]==-1?"image/jpeg":"";
        valid(!type.isEmpty(),"仅支持 PDF、PNG 或 JPEG");
        String digest=sha(data);
        return store.write("customer.upload",Arrays.asList(customer,caseId,digest),()->{
            String id=UUID.randomUUID().toString();
            var dest=file(id);
            try {
                Files.createDirectories(root);
                Files.write(dest,data,StandardOpenOption.CREATE_NEW);
            } catch(IOException e){throw new IllegalStateException(e);}
            TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization(){
                public void afterCompletion(int status) {
                    if(status==STATUS_ROLLED_BACK)try {Files.deleteIfExists(dest);}catch(IOException e){throw new IllegalStateException(e);}
                }
            });
            store.db.update("""
              INSERT INTO stored_file(id,owner_id,case_id,object_key,content_type,bytes_size,sha256,customer_id)
              VALUES(?,?,?,?,?,?,?,?)
              """,id,actor(),caseId,id,type,data.length,digest,customer);
            return Map.of("id",id,"sha256",digest);
        });
    }
    @GetMapping("/{id}")
    @PreAuthorize("hasAuthority('customer.read')")
    public ResponseEntity<byte[]> download(@PathVariable long customer,@PathVariable UUID id) throws IOException{
        store.scope.requireCustomer(actor(),customer,"customer.read");
        var record=store.one("SELECT object_key,sha256 FROM stored_file WHERE id=? AND customer_id=?",id.toString(),customer);
        byte[] data=Files.readAllBytes(file(record.get("object_key").toString()));
        unchanged(sha(data).equals(record.get("sha256")));
        return ResponseEntity.ok().header("Content-Disposition","attachment; filename="+id)
            .header("Content-Type","application/octet-stream").header("Cache-Control","no-store").body(data);
    }
}
