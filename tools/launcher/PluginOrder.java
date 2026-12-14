package com.tj.oblivion;

import java.io.*;
import java.util.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;

/** Read the TES4 header only. Never edit a Data file or its date. */
final class PluginOrder {
    static final String BASE = "FalloutNV.esm";
    static final String[] OFFICIAL = {BASE,"DeadMoney.esm","HonestHearts.esm","OldWorldBlues.esm",
        "LonesomeRoad.esm","GunRunnersArsenal.esm","CaravanPack.esm","ClassicPack.esm",
        "MercenaryPack.esm","TribalPack.esm","FalloutNV_lang.esp"};
    static File find(File parent, String name) {
        File f = new File(parent, name);
        if (f.exists()) return f;
        String[] list = parent.list();
        if (list != null) for (String n : list) if (name.equalsIgnoreCase(n)) return new File(parent,n);
        return f;
    }
    static class Entry {
        final String name;
        final List<String> needs = new ArrayList<>();
        boolean active, master, official, broken;
        Entry(File f) {
            name = f.getName();
            for (String n : OFFICIAL) if (n.equalsIgnoreCase(name)) official = true;
            master = name.toLowerCase(Locale.ROOT).endsWith(".esm");
            try (RandomAccessFile in = new RandomAccessFile(f,"r")) {
                if (in.readInt()!=0x54455334) throw new IOException();
                long end = 24L + Integer.reverseBytes(in.readInt());
                if (end < 24 || end > in.length() || end > 16*1024*1024) throw new IOException();
                master |= (Integer.reverseBytes(in.readInt()) & 1) != 0;
                in.seek(24);
                while (in.getFilePointer()+6 <= end) {
                    int type=in.readInt(), n=Short.reverseBytes(in.readShort()) & 65535;
                    if (in.getFilePointer()+n > end) throw new IOException();
                    if (type==0x4d415354 && n>1) {
                        byte[] bytes=new byte[n];
                        in.readFully(bytes);
                        needs.add(new String(bytes,0,n-1,StandardCharsets.ISO_8859_1));
                    } else in.seek(in.getFilePointer()+n);
                }
            } catch (IOException e) { broken = true; }
        }
        boolean base() { return name.equalsIgnoreCase(BASE); }
    }

    final List<Entry> list = new ArrayList<>();
    final Map<String,Entry> names = new TreeMap<>(String.CASE_INSENSITIVE_ORDER);
    final File output;
    boolean dirty;

    PluginOrder(File game) throws IOException {
        File data = find(game,"Data");
        File[] files=data.listFiles();
        if (files==null) throw new IOException("Cannot read Data");
        Arrays.sort(files, Comparator.comparingLong(File::lastModified).thenComparing(File::getName));
        for (File f:files) {
            String name=f.getName();
            if (!f.isFile() || !name.matches("(?i).+\\.es[mp]")) continue;
            Entry e=new Entry(f);
            names.put(name,e);
            list.add(e);
        }
        output=find(new File(game,"port/save/Documents/FalloutNV"), "plugins.txt");
        File src=output.exists()?output:find(game,"plugins.txt");
        List<Entry> ordered=new ArrayList<>();
        if (src.exists()) {
            try (BufferedReader r=new BufferedReader(new InputStreamReader(new FileInputStream(src),StandardCharsets.UTF_8))) {
                String s;
                while ((s=r.readLine())!=null) {
                    Entry e=names.get(s.replace("\ufeff","").trim().replaceFirst("^\\*",""));
                    if (e!=null && !e.active) { e.active=true; ordered.add(e); }
                }
            }
        } else for (String n:OFFICIAL) {
            Entry e=names.get(n);
            if (e!=null) { e.active=true; ordered.add(e); }
        }
        for (Entry e:list) if (!ordered.contains(e)) ordered.add(e);
        list.clear();
        list.addAll(ordered);
        Entry base=names.get(BASE);
        if (base!=null) { base.active=true; list.remove(base); list.add(0,base); }
    }

    String warning(Entry e) {
        if (e.broken) return "Invalid TES4 header";
        for (String name:e.needs) {
            Entry d=names.get(name);
            if (d==null || !d.active || list.indexOf(d)>=list.indexOf(e)) return "Needs "+name+" first";
        }
        return null;
    }
    private void visit(Entry e, List<Entry> out, Set<Entry> stack) throws IOException {
        if (out.contains(e)) return;
        if (!stack.add(e)) throw new IOException("Circular dependency at "+e.name);
        for (String name:e.needs) {
            Entry dep=names.get(name);
            if (dep!=null) visit(dep,out,stack);
        }
        stack.remove(e);
        out.add(e);
    }
    void sort() throws IOException {
        List<Entry> out=new ArrayList<>();
        Set<Entry> stack=new HashSet<>();
        for (Entry e:list) if (e.base()) visit(e,out,stack);
        for (Entry e:list) if (e.master) visit(e,out,stack);
        for (Entry e:list) visit(e,out,stack);
        list.clear(); list.addAll(out); dirty=true;
    }
    void save() throws IOException {
        if (!dirty) return;
        if (!names.containsKey(BASE)) throw new IOException("Missing "+BASE);
        StringBuilder text=new StringBuilder();
        boolean plugins=false;
        for (Entry e:list) if (e.active) {
            String error=warning(e);
            if (error!=null) throw new IOException(e.name+" · "+error);
            if (e.master && plugins) throw new IOException("Place masters first or use Auto-order");
            if (!e.master) plugins=true;
            text.append(e.name).append("\r\n");
        }
        Files.createDirectories(output.getParentFile().toPath());
        Path tmp=Files.createTempFile(output.getParentFile().toPath(),"plugins",".tmp");
        try {
            Files.write(tmp,text.toString().getBytes(StandardCharsets.UTF_8));
            Files.move(tmp,output.toPath(),StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
            dirty=false;
        } finally { Files.deleteIfExists(tmp); }
    }
}
