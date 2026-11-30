package com.recvx.android;

import android.app.Activity;
import android.content.ClipData;
import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Intent;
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
    public static void share(Activity activity){
        File logs=new File(activity.getFilesDir(),"logs");
        if(!new File(logs,"recvx.log").isFile()){
            Toast.makeText(activity,"No game log yet",Toast.LENGTH_SHORT).show();return;
        }
        new android.app.AlertDialog.Builder(activity)
            .setTitle("Share full diagnostic logs?")
            .setMessage("Includes the complete available game log, GPU clock requests and session settings. Logs may contain local paths and device information. No game assets or save files are included. Choose a destination yourself.")
            .setNegativeButton("Cancel",null)
            .setPositiveButton("Export",(dialog,which)->{
                Toast.makeText(activity,"Preparing diagnostic ZIP",Toast.LENGTH_SHORT).show();
                new Thread(()->{
                    File output=null;
                    try{
                        File root=new File(activity.getCacheDir(),PREFIX);
                        if(!root.isDirectory()&&!root.mkdirs())throw new IOException("Cannot create export folder");
                        File[] old=root.listFiles();
                        if(old!=null)for(File f:old)
                            if(f.getName().matches("RECVX-diagnostics-[0-9a-f-]{36}\\.zip") &&
                               System.currentTimeMillis()-f.lastModified()>7L*24*60*60*1000)f.delete();
                        output=new File(root,"RECVX-diagnostics-"+UUID.randomUUID()+".zip");
                        try(ZipOutputStream zip=new ZipOutputStream(new BufferedOutputStream(new FileOutputStream(output)))){
                            copySnapshot(zip,new File(logs,"recvx.log"),"recvx.log");
                            copySnapshot(zip,new File(logs,"gpu-clocks.log"),"gpu-clocks.log");
                            copySnapshot(zip,new File(logs,"driver-loader.log"),"driver-loader.log");
                            copySnapshot(zip,new File(logs,"session-settings.txt"),"session-settings.txt");
                            zip.putNextEntry(new ZipEntry("export-info.txt"));
                            String info="RECVX diagnostic snapshot\nExport UTC epoch ms: "+System.currentTimeMillis()+
                                "\nFull available logs at export time. Active logs may grow during export.\n"+
                                "No system-wide logcat, native tombstones, game assets or saves collected.\n";
                            zip.write(info.getBytes(StandardCharsets.UTF_8));zip.closeEntry();
                        }
                        Uri uri=new Uri.Builder().scheme("content").authority(activity.getPackageName()+".diagnostics")
                            .appendPath(output.getName()).build();
                        activity.runOnUiThread(()->{
                            if(activity.isFinishing()||activity.isDestroyed())return;
                            Intent send=new Intent(Intent.ACTION_SEND).setType("application/zip")
                                .putExtra(Intent.EXTRA_SUBJECT,"RECVX full diagnostics")
                                .putExtra(Intent.EXTRA_STREAM,uri)
                                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                            send.setClipData(ClipData.newRawUri("RECVX diagnostics",uri));
                            activity.startActivity(Intent.createChooser(send,"Share RECVX diagnostics"));
                        });
                    }catch(Exception e){
                        if(output!=null)output.delete();
                        activity.runOnUiThread(()->Toast.makeText(activity,"Export failed: "+e.getMessage(),Toast.LENGTH_LONG).show());
                    }
                },"recvx-diagnostic-export").start();
            }).show();
    }
}
