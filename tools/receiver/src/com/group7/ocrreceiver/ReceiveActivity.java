package com.group7.ocrreceiver;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.widget.Toast;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;

// receives a shared PDF and saves it to files/inbox/ (read back with: adb shell run-as com.group7.ocrreceiver ...)
public class ReceiveActivity extends Activity {
    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        Intent it = getIntent();
        Uri uri = it.getParcelableExtra(Intent.EXTRA_STREAM);
        String msg;
        try {
            File dir = new File(getFilesDir(), "inbox");
            dir.mkdirs();
            File out = new File(dir, System.currentTimeMillis() + ".pdf.part");
            try (InputStream in = getContentResolver().openInputStream(uri);
                 OutputStream os = new FileOutputStream(out)) {
                byte[] buf = new byte[65536];
                int n;
                while ((n = in.read(buf)) > 0) os.write(buf, 0, n);
            }
            File done = new File(dir, out.getName().replace(".part", ""));
            out.renameTo(done);
            msg = "Saved " + done.getName();
        } catch (Exception e) {
            msg = "Save failed: " + e;
        }
        Toast.makeText(this, msg, Toast.LENGTH_SHORT).show();
        finish();
    }
}
