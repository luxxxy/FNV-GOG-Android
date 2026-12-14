package com.tj.oblivion;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Build;
import android.system.Os;
import java.io.*;
import java.util.*;
import java.util.zip.*;
import java.nio.file.Files;
import org.json.JSONObject;

final class GpuDrivers {
    static final class Driver {
        final File dir;
        final String lib, name;
        Driver(File dir) throws Exception {
            this.dir=dir;
            File meta=new File(dir,"meta.json");
            if (meta.length()>65536) throw new IOException("Invalid driver metadata");
            JSONObject obj=new JSONObject(new String(Files.readAllBytes(meta.toPath()),"UTF-8"));
            lib=obj.getString("libraryName");
            if (!lib.matches("[a-zA-Z0-9_+.-]+\\.so")) throw new IOException("Invalid library name");
            name=obj.optString("name",lib);
            if (obj.optInt("minApi",0)>Build.VERSION.SDK_INT) throw new IOException("Requires newer Android");
            try (RandomAccessFile in=new RandomAccessFile(new File(dir,lib),"r")) {
                if (in.readInt()!=0x7f454c46 || in.read()!=2 || in.read()!=1) throw new IOException("Not a 64-bit library");
                in.seek(16);
                if (in.readInt()!=0x0300b700) throw new IOException("Requires an arm64 driver");
            }
        }
        public String toString(){return name;}
    }
    static File root(Context c){return new File(c.getFilesDir(),"drivers");}
    static List<Driver> installed(Context c) {
        ArrayList<Driver> list=new ArrayList<>();
        File[] dirs=root(c).listFiles();
        if (dirs!=null) for (File f:dirs) try { list.add(new Driver(f)); } catch(Exception ignored){}
        return list;
    }
    static void remove(File dir) {
        File[] children=dir.listFiles();
        if (children!=null) for (File f:children) f.delete();
        dir.delete();
    }
    static Driver install(Context c, Uri uri) throws Exception {
        File dir=new File(root(c),UUID.randomUUID().toString());
        if (!dir.mkdirs()) throw new IOException("Cannot create driver directory");
        try (ZipInputStream zip=new ZipInputStream(new BufferedInputStream(c.getContentResolver().openInputStream(uri)))) {
            byte[] buf=new byte[65536];
            int total=0, count=0;
            for (ZipEntry e;(e=zip.getNextEntry())!=null;) {
                String n=e.getName();
                if (++count>128) throw new IOException("Too many ZIP entries");
                boolean keep=n.equals("meta.json") || n.matches("[a-zA-Z0-9_+.-]+\\.so");
                File dest=keep?new File(dir,n):null;
                if (keep && !dest.createNewFile()) throw new IOException("Duplicate library");
                try (OutputStream out=keep?new FileOutputStream(dest):null) {
                    for(int len;(len=zip.read(buf))!=-1;) {
                        total+=len;
                        if(total>256*1024*1024) throw new IOException("Driver ZIP too large");
                        if(keep) out.write(buf,0,len);
                    }
                }
                if(keep && !dest.setReadOnly()) throw new IOException("Could not protect driver");
            }
            return new Driver(dir);
        } catch(Exception ex) { remove(dir); throw ex; }
    }
    static void configure(Context c, SharedPreferences prefs) throws Exception {
        Os.unsetenv("NV_DRIVER_LIB");
        String choice=prefs.getString("driver","");
        if(choice.isEmpty()) return;
        for (Driver d:installed(c)) if(d.dir.getName().equals(choice)) {
            Os.setenv("NV_DRIVER_DIR",d.dir.getAbsolutePath()+"/",true);
            Os.setenv("NV_DRIVER_HOOKS",c.getApplicationInfo().nativeLibraryDir+"/",true);
            Os.setenv("NV_DRIVER_CACHE",c.getCacheDir().getAbsolutePath()+"/",true);
            Os.setenv("NV_DRIVER_LIB",d.lib,true);
            return;
        }
        throw new IOException("Missing GPU driver. Using system driver.");
    }
}
