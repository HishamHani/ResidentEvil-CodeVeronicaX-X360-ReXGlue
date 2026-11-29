package com.recvx.android;

import android.os.Build;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.HashSet;
import java.util.UUID;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import org.json.JSONObject;

/** App-private ZIP importer. Validation is structural, not a trust guarantee. */
final class DriverZip {
    private static final long LIMIT=128L*1024*1024;
    static final class Installed {
        final File dir; final String library,name;
        Installed(File dir,String library,String name){this.dir=dir;this.library=library;this.name=name;}
    }
    static Installed install(File files,InputStream input)throws Exception{
        if(Build.VERSION.SDK_INT<29)throw new IOException("Custom drivers require Android 10 or newer");
        if(input==null)throw new IOException("Cannot read ZIP");
        File parent=new File(files,"gpu-drivers");
        if(!parent.isDirectory()&&!parent.mkdirs())throw new IOException("Cannot create driver directory");
        File dir=new File(parent,UUID.randomUUID().toString());
        if(!dir.mkdir())throw new IOException("Cannot create private driver folder");
        boolean success=false;
        try {
            long total=0;int count=0;HashSet<String> names=new HashSet<>();
            try(ZipInputStream zip=new ZipInputStream(new BufferedInputStream(input))){
                ZipEntry entry;byte[] buffer=new byte[65536];
                while((entry=zip.getNextEntry())!=null){
                    String name=entry.getName();
                    if(++count>64||!name.matches("[A-Za-z0-9_.+-]{1,160}")||name.equals(".")||name.equals("..")||entry.isDirectory()||
                       !names.add(name))throw new IOException("Unsafe or non-root ZIP entry");
                    if(!name.equals("meta.json")&&!name.endsWith(".so"))throw new IOException("Only meta.json and shared libraries are supported");
                    long entryLimit=name.equals("meta.json")?65536:LIMIT;
                    long bytes=0;
                    File target=new File(dir,name);
                    try(OutputStream out=new FileOutputStream(target)){
                        int n;while((n=zip.read(buffer))!=-1){
                            bytes+=n;total+=n;
                            if(bytes>entryLimit||total>LIMIT)throw new IOException("Driver archive too large");
                            out.write(buffer,0,n);
                        }
                    }
                    if(name.endsWith(".so"))validateElf(target);
                    zip.closeEntry();
                }
            }
            File meta=new File(dir,"meta.json");
            if(!meta.isFile())throw new IOException("Missing meta.json");
            byte[] json=new byte[(int)meta.length()];
            try(DataInputStream stream=new DataInputStream(new FileInputStream(meta))){stream.readFully(json);}
            JSONObject data=new JSONObject(new String(json,StandardCharsets.UTF_8));
            String library=data.getString("libraryName");
            if(!library.matches("[A-Za-z0-9_.+-]{1,160}\\.so")||!new File(dir,library).isFile())
                throw new IOException("Missing declared driver library");
            if(data.optInt("minApi",29)>Build.VERSION.SDK_INT)throw new IOException("Driver requires a newer Android version");
            success=true;
            return new Installed(dir,library,data.optString("name",library));
        }finally{
            if(!success){File[] children=dir.listFiles();if(children!=null)for(File f:children)f.delete();dir.delete();}
        }
    }
    private static void validateElf(File f)throws IOException{
        byte[] header=new byte[20];
        try(DataInputStream in=new DataInputStream(new FileInputStream(f))){in.readFully(header);}
        if(header[0]!=0x7f||header[1]!='E'||header[2]!='L'||header[3]!='F'||header[4]!=2||header[5]!=1||
            header[16]!=3||header[17]!=0||(header[18]&255)!=183||header[19]!=0)
            throw new IOException("Not a little-endian ARM64 shared ELF: "+f.getName());
    }
}
