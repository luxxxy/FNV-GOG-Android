package com.tj.oblivion;
import java.io.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
public final class TestOrder {
    static void file(File data,String name,String dep)throws IOException{
        byte[] bytes=(dep+"\0").getBytes(StandardCharsets.UTF_8);
        try(DataOutputStream out=new DataOutputStream(new FileOutputStream(new File(data,name)))) {
            out.writeBytes("TES4");out.writeInt(Integer.reverseBytes(dep.isEmpty()?0:6+bytes.length)); out.write(new byte[16]);
            if(!dep.isEmpty()){out.writeBytes("MAST");out.writeShort(Short.reverseBytes((short)bytes.length));out.write(bytes);}
        }
    }
    public static void main(String[] args)throws Exception{
        File game=Files.createTempDirectory("load-order").toFile(), data=new File(game,"DATA");
        data.mkdir();
        file(data,"FalloutNV.esm","");
        file(data,"DeadMoney.esm","FalloutNV.esm");
        file(data,"Patch.esp","deadmoney.esm");
        file(data,"Other.esp","Patch.esp");
        PluginOrder p=new PluginOrder(game);
        assert p.list.get(0).base() && p.list.get(1).active;
        assert !p.names.get("patch.ESP").active;
        p.names.get("other.esp").active=true;
        p.dirty=true;
        try{p.save();throw new AssertionError();}catch(IOException ok){}
        assert !p.output.exists();
        p.names.get("PATCH.esp").active=true;
        java.util.Collections.swap(p.list,1,3);
        p.sort();p.save();
        String actual=new String(Files.readAllBytes(p.output.toPath()),"UTF-8");
        assert actual.equals("FalloutNV.esm\r\nDeadMoney.esm\r\nPatch.esp\r\nOther.esp\r\n"):actual;
        PluginOrder reopened=new PluginOrder(game);
        assert reopened.list.get(3).active;
        file(data,"Loop.esp","Loop.esp");
        try { new PluginOrder(game).sort();throw new AssertionError();}catch(IOException ok){}
        assert Labels.get("Graphics",5).equals("Grafika");
        System.out.println("PASS activation, missing masters, order, persistence, cycles and labels");
    }
}
