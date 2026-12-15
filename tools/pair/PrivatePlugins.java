package com.tj.oblivion;

import java.io.*;
import java.security.*;
import java.util.Locale;

final class PrivatePlugins {
    static final String STEWIE="nvse_stewie_tweaks.dll", KN="kNVSE.dll";
    private static File checked(File from, File dest, String expected) throws Exception {
        MessageDigest hash=MessageDigest.getInstance("SHA-256");
        File temp=File.createTempFile("nvse-", ".tmp",dest.getParentFile());
        try {
            try(InputStream in=new FileInputStream(from); OutputStream out=new FileOutputStream(temp)){
                byte[] buf=new byte[32768];
                int n,total=0;
                while((n=in.read(buf))!=-1) {
                    if((total+=n)>2*1024*1024) throw new IOException("Unexpected plugin size");
                    hash.update(buf,0,n);
                    out.write(buf,0,n);
                }
            }
            StringBuilder hex=new StringBuilder();
            for(byte b:hash.digest()) hex.append(String.format(Locale.ROOT,"%02x",b&255));
            if(!expected.equals(hex.toString())) throw new IOException("Unsupported version of "+from.getName());
            if(!temp.renameTo(dest)) throw new IOException("Cannot stage "+dest.getName());
            return dest;
        } finally { temp.delete(); }
    }
    static void prepare(File game,File target) throws Exception {
        File dir=PluginOrder.find(PluginOrder.find(PluginOrder.find(game,"Data"),"NVSE"),"Plugins");
        checked(PluginOrder.find(dir,STEWIE),new File(target,STEWIE),"c19007b47f39df2ce07cfc1add1a27090302cf35e1673ba35bee61cb5800db95");
        checked(PluginOrder.find(dir,KN),new File(target,KN),"90b7f3ed995ccd76027fa2ba4f594ad20c6e09334b4071da2534a90d079bea55");
        File ini=PluginOrder.find(dir,"nvse_stewie_tweaks.ini");
        if(!ini.exists() && !ini.createNewFile()) throw new IOException("Cannot create Stewie Tweaks INI");
    }
}
