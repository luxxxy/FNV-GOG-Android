package com.tj.oblivion;

import android.content.Context;
import android.content.SharedPreferences;
import android.system.Os;
import android.widget.Toast;

final class RuntimeOptions {
    private static void set(String key,String value) throws Exception {
        if (value==null || value.length()==0) Os.unsetenv(key);
        else Os.setenv(key,value,true);
    }
    static void apply(Context context) {
        SharedPreferences p=context.getSharedPreferences("launcher",Context.MODE_PRIVATE);
        try {
            set("DXVK_HUD",p.getBoolean("fps",false)?"fps":null);
            set("DXVK_FRAME_RATE",new String[]{"","15","30","45","60","90","120"}[p.getInt("cap",0)]);
            set("NV_NO_VSYNC",p.getBoolean("vsync",true)?null:"1");
            set("NV_SKIP",p.getBoolean("skipvid",true)?"1":null);
            set("NV_LANG",new String[]{"","ENGLISH","FRENCH","GERMAN","ITALIAN","SPANISH","POLISH","RUSSIAN","CZECH","JAPANESE"}[p.getInt("gameLang",0)]);
            set("LB_GPU_VENDOR",new String[]{"","nvidia","keep","amd","intel"}[p.getInt("gpu",0)]);
            set("SDL_AUDIODRIVER",new String[]{"","android","AAudio","openslES"}[p.getInt("backend",0)]);
            set("NV_DIGITAL",p.getBoolean("digital",false)?"1":"0");
            set("NV_HIDE",p.getBoolean("hidepad",false)?"1":null);
            int[] percent={50,75,100,125,150,200};
            set("NV_LOOK",Integer.toString(percent[p.getInt("look",2)]));
            int gyro=p.getInt("gyro",0);
            set("NV_GYRO",gyro==0?"0":Integer.toString(percent[p.getInt("gain",2)]*250));
            set("NV_AIM",gyro==2?"1":"0");
            set("NV_HORIZ",p.getBoolean("invertX",false)?"-1":"1");
            set("NV_VERT",p.getBoolean("invertY",false)?"-1":"1");
            StringBuilder pad=new StringBuilder();
            for(int i=0;i<24;i++) pad.append(p.getInt("pad"+i,i)).append(',');
            set("NV_PAD",pad.toString());
            GpuDrivers.configure(context,p);
        } catch(Exception e) {
            Toast.makeText(context,e.getMessage(),Toast.LENGTH_LONG).show();
        }
    }
}
