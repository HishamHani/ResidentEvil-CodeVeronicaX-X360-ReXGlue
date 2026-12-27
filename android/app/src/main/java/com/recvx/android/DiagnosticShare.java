package com.recvx.android;

import android.app.Activity;
import android.content.ClipData;
import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import android.widget.Toast;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/** Only explicitly exported diagnostic archives may be shared, read-only. */
public final class DiagnosticShare extends ContentProvider {
    private static final String PREFIX = "diagnostic-exports";
    @Override public boolean onCreate() { return true; }

    private File resolve(Uri uri) throws FileNotFoundException {
        if (getContext() == null ||
            !(getContext().getPackageName()+".diagnostics").equals(uri.getAuthority()) ||
            uri.getPathSegments().size()!=1) throw new FileNotFoundException();
        String name=uri.getLastPathSegment();
        if(name==null || !name.matches("RECVX-diagnostics-[0-9a-f-]{36}\\.zip"))
            throw new FileNotFoundException();
        File root=new File(getContext().getCacheDir(),PREFIX);
        File file=new File(root,name);
        try {
            if(!file.isFile() || !root.getCanonicalFile().equals(file.getCanonicalFile().getParentFile()))
                throw new FileNotFoundException();
        } catch(IOException e) { throw new FileNotFoundException(); }
        return file;
    }
    @Override public ParcelFileDescriptor openFile(Uri uri,String mode) throws FileNotFoundException {
        if(!"r".equals(mode))throw new FileNotFoundException("Read only");
        return ParcelFileDescriptor.open(resolve(uri),ParcelFileDescriptor.MODE_READ_ONLY);
    }
    @Override public String getType(Uri uri){return "application/zip";}
    @Override public Cursor query(Uri uri,String[] projection,String selection,String[] selectionArgs,String sortOrder){
        File file;
        try{file=resolve(uri);}catch(FileNotFoundException e){return null;}
        String[] columns=projection==null?new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE}:projection;
        MatrixCursor cursor=new MatrixCursor(columns);
        Object[] row=new Object[columns.length];
        for(int i=0;i<columns.length;i++){
            if(OpenableColumns.DISPLAY_NAME.equals(columns[i]))row[i]=file.getName();
            else if(OpenableColumns.SIZE.equals(columns[i]))row[i]=file.length();
        }
        cursor.addRow(row);return cursor;
    }
    @Override public Uri insert(Uri uri,ContentValues values){throw new UnsupportedOperationException();}
    @Override public int update(Uri uri,ContentValues values,String selection,String[] args){throw new UnsupportedOperationException();}
    @Override public int delete(Uri uri,String selection,String[] args){throw new UnsupportedOperationException();}

    private static void copySnapshot(ZipOutputStream zip,File file,String name) throws IOException {
        if(!file.isFile())return;
        try(FileInputStream in=new FileInputStream(file)){
            long remaining=file.length();
            zip.putNextEntry(new ZipEntry(name));
            byte[] buffer=new byte[64*1024];
            while(remaining>0){
                int n=in.read(buffer,0,(int)Math.min(remaining,buffer.length));
                if(n<0)break;
                zip.write(buffer,0,n);remaining-=n;
            }
            zip.closeEntry();
        }
    }
    private static final int DOWNLOAD_PERMISSION=7402;
    public static boolean onPermissionResult(Activity activity,int request,int[] grants){
        if(request!=DOWNLOAD_PERMISSION)return false;
        if(grants.length>0&&grants[0]==android.content.pm.PackageManager.PERMISSION_GRANTED)
            saveToDownloads(activity);
        else Toast.makeText(activity,"Download permission denied; no ZIP saved",Toast.LENGTH_LONG).show();
        return true;
    }

    public static void saveToDownloads(Activity activity){
        File logs=new File(activity.getFilesDir(),"logs");
        if(!new File(logs,"recvx.log").isFile()){
            Toast.makeText(activity,"No game log yet",Toast.LENGTH_SHORT).show();return;
        }
        if(android.os.Build.VERSION.SDK_INT<29&&
           activity.checkSelfPermission(android.Manifest.permission.WRITE_EXTERNAL_STORAGE)!=android.content.pm.PackageManager.PERMISSION_GRANTED){
            activity.requestPermissions(new String[]{android.Manifest.permission.WRITE_EXTERNAL_STORAGE},DOWNLOAD_PERMISSION);
            return;
        }
        Toast.makeText(activity,"Saving diagnostic ZIP to Downloads…",Toast.LENGTH_SHORT).show();
        new Thread(()->{
            String name="RECVX-diagnostics-"+UUID.randomUUID()+".zip";
            Uri pending=null;
            File legacyTemp=null;
            try{
                if(android.os.Build.VERSION.SDK_INT>=29){
                    ContentValues values=new ContentValues();
                    values.put(android.provider.MediaStore.MediaColumns.DISPLAY_NAME,name);
                    values.put(android.provider.MediaStore.MediaColumns.MIME_TYPE,"application/zip");
                    values.put(android.provider.MediaStore.MediaColumns.RELATIVE_PATH,android.os.Environment.DIRECTORY_DOWNLOADS+"/");
                    values.put(android.provider.MediaStore.MediaColumns.IS_PENDING,1);
                    pending=activity.getContentResolver().insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI,values);
                    if(pending==null)throw new IOException("Cannot create Downloads entry");
                    OutputStream out=activity.getContentResolver().openOutputStream(pending,"w");
                    if(out==null)throw new IOException("Cannot open Downloads entry");
                    writeZip(logs,out);
                    ContentValues publish=new ContentValues();
                    publish.put(android.provider.MediaStore.MediaColumns.IS_PENDING,0);
                    if(activity.getContentResolver().update(pending,publish,null,null)!=1)
                        throw new IOException("Cannot publish diagnostic ZIP");
                    pending=null;
                }else{
                    File folder=android.os.Environment.getExternalStoragePublicDirectory(android.os.Environment.DIRECTORY_DOWNLOADS);
                    if(!folder.isDirectory()&&!folder.mkdirs())throw new IOException("Cannot create Downloads folder");
                    File destination=new File(folder,name);
                    legacyTemp=new File(folder,"."+name+".part");
                    writeZip(logs,new FileOutputStream(legacyTemp));
                    if(!legacyTemp.renameTo(destination))throw new IOException("Cannot publish diagnostic ZIP");
                    legacyTemp=null;
                }
                activity.runOnUiThread(()->Toast.makeText(activity,"Saved to Download/"+name,Toast.LENGTH_LONG).show());
            }catch(Exception e){
                if(pending!=null)try{activity.getContentResolver().delete(pending,null,null);}catch(Exception ignored){}
                if(legacyTemp!=null)legacyTemp.delete();
                activity.runOnUiThread(()->Toast.makeText(activity,"Export failed: "+e.getMessage(),Toast.LENGTH_LONG).show());
            }
        },"recvx-diagnostic-export").start();
    }
    private static void writeZip(File logs,OutputStream out) throws IOException{
        try(OutputStream owned=out;ZipOutputStream zip=new ZipOutputStream(new BufferedOutputStream(owned))){
            copySnapshot(zip,new File(logs,"recvx.log"),"recvx.log");
            copySnapshot(zip,new File(logs,"gpu-clocks.log"),"gpu-clocks.log");
            copySnapshot(zip,new File(logs,"driver-loader.log"),"driver-loader.log");
            copySnapshot(zip,new File(logs,"session-settings.txt"),"session-settings.txt");
            for (int mode : new int[]{26, 25, -1}) {
                String file = FrameTrial.name(mode);
                copySnapshot(zip, new File(logs, file), file);
            }
            zip.putNextEntry(new ZipEntry("export-info.txt"));
            String info="RECVX diagnostic snapshot\nExport UTC epoch ms: "+System.currentTimeMillis()+
                "\nFull available logs at export time. Active logs may grow during export.\n"+
                "No system-wide logcat, native tombstones, game assets or saves collected.\n";
            zip.write(info.getBytes(StandardCharsets.UTF_8));zip.closeEntry();
        }
    }
    public static void copyPerformance(Activity activity){
            File log=new File(activity.getFilesDir(),"logs/recvx.log");
            if(!log.isFile()){Toast.makeText(activity,"No game log yet",Toast.LENGTH_SHORT).show();return;}
            try(java.io.RandomAccessFile f=new java.io.RandomAccessFile(log,"r")){
                // Preserve the boot driver and precompile records even when a long
                // session moves them outside the tail of the log.
                long length=f.length();
                int headSize=(int)Math.min(length,256*1024);
                byte[] head=new byte[headSize]; f.readFully(head);
                StringBuilder boot=new StringBuilder();
                for(String line:new String(head,java.nio.charset.StandardCharsets.UTF_8).split("\\r?\\n")){
                    if(line.contains("RECVX PERF:")&&(line.contains("driverName:")||line.contains("Vulkan device")||
                       line.contains("custom Vulkan loader")||line.contains("startup_precompile")||
                       line.contains("native_pipeline_cache")||line.contains("render_pipeline_cache")||line.contains("dense_host_memory")||line.contains("ADPF")||line.contains("mobile_affinity")))
                        boot.append(line).append('\n');
                }
                long start=Math.max(0,length-96*1024);
                f.seek(start); byte[] bytes=new byte[(int)(length-start)];f.readFully(bytes);
                String data=new String(bytes,java.nio.charset.StandardCharsets.UTF_8);
                StringBuilder perf=new StringBuilder();
                for(String line:data.split("\\r?\\n"))if(line.contains("RECVX PERF:"))perf.append(line).append('\n');
                String report=boot.toString()+(perf.length()>0?perf.toString():data);
                String trials = FrameTrial.recent(log.getParentFile());
                if (!trials.isEmpty()) report += "\nLast completed GAME tests by profile\n" + trials;
                File clockLog=new File(activity.getFilesDir(),"logs/gpu-clocks.log");
                if(clockLog.isFile())try(java.io.RandomAccessFile cf=new java.io.RandomAccessFile(clockLog,"r")){
                    long clockLength=cf.length();long offset=Math.max(0,clockLength-8192);cf.seek(offset);
                    byte[] clockBytes=new byte[(int)(clockLength-offset)];cf.readFully(clockBytes);
                    report+="\nGPU clock requests:\n"+new String(clockBytes,java.nio.charset.StandardCharsets.UTF_8);
                }catch(java.io.IOException ignored){}
                android.content.ClipboardManager clipboard=(android.content.ClipboardManager)activity.getSystemService(android.content.Context.CLIPBOARD_SERVICE);
                if(clipboard==null)throw new IOException("Clipboard unavailable");
                ClipData clip=ClipData.newPlainText("RECVX performance",report);
                // Suppress public clipboard previews for diagnostic text containing local paths.
                android.os.PersistableBundle extras=new android.os.PersistableBundle();
                extras.putBoolean("android.content.extra.IS_SENSITIVE",true);
                clip.getDescription().setExtras(extras);
                clipboard.setPrimaryClip(clip);
                Toast.makeText(activity,"Performance log copied to clipboard",Toast.LENGTH_SHORT).show();
            }catch(Exception e){Toast.makeText(activity,"Cannot read log: "+e.getMessage(),Toast.LENGTH_LONG).show();}
    }
}
