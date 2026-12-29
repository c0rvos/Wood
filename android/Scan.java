package app.wood.companion;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Bitmap;
import android.hardware.Camera;
import android.os.Bundle;
import android.view.*;
import android.widget.*;
import com.google.zxing.*;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
import java.util.concurrent.*;

@SuppressWarnings("deprecation")
public class Scan extends Activity implements SurfaceHolder.Callback {
    private Camera camera;
    private final ExecutorService decoder=Executors.newSingleThreadExecutor();
    private SurfaceView view;
    public static String decode(Bitmap bitmap)throws Exception{
        int w=bitmap.getWidth(),h=bitmap.getHeight();
        int[] pixels=new int[w*h];
        bitmap.getPixels(pixels,0,w,0,0,w,h);
        return read(new RGBLuminanceSource(w,h,pixels));
    }
    private static String read(LuminanceSource src)throws Exception{
        return new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(src))).getText();
    }
    public void onCreate(Bundle state){
        super.onCreate(state);
        FrameLayout root=new FrameLayout(this);
        view=new SurfaceView(this);
        root.addView(view);
        TextView tip=new TextView(this);
        tip.setText("Center the WOOD QR from your PC");
        tip.setGravity(Gravity.CENTER);tip.setTextSize(17);tip.setPadding(24,72,24,42);
        tip.setBackgroundColor(0xca17142c);
        root.addView(tip,new FrameLayout.LayoutParams(-1,-2,Gravity.BOTTOM));
        setContentView(root);
        view.getHolder().addCallback(this);
    }
    public void surfaceCreated(SurfaceHolder h){start(h);}
    public void surfaceChanged(SurfaceHolder h,int f,int w,int height){}
    public void surfaceDestroyed(SurfaceHolder h){release();}
    protected void onResume(){super.onResume();if(view.getHolder().getSurface().isValid())start(view.getHolder());}
    protected void onPause(){release();super.onPause();}
    protected void onDestroy(){decoder.shutdownNow();super.onDestroy();}
    void release(){if(camera!=null){camera.release();camera=null;}}
    void start(SurfaceHolder h){
        if(camera!=null)return;
        try{
            camera=Camera.open();
            Camera.Parameters p=camera.getParameters();
            if(p.getSupportedFocusModes().contains("continuous-picture"))p.setFocusMode("continuous-picture");
            camera.setParameters(p);
            Camera.CameraInfo info=new Camera.CameraInfo();Camera.getCameraInfo(0,info);
            camera.setDisplayOrientation((info.orientation+360-getWindowManager().getDefaultDisplay().getRotation()*90)%360);
            camera.setPreviewDisplay(h);camera.startPreview();next();
        }catch(Exception e){Toast.makeText(this,"Camera unavailable. Open a QR image instead.",Toast.LENGTH_LONG).show();finish();}
    }
    void next(){
        if(camera==null)return;
        camera.setOneShotPreviewCallback((bytes,cam)->{
            if(cam!=camera)return;
            Camera.Size s=cam.getParameters().getPreviewSize();
            decoder.execute(()->{
                try{
                    String code=read(new PlanarYUVLuminanceSource(bytes,s.width,s.height,0,0,s.width,s.height,false));
                    runOnUiThread(()->{if(cam==camera){setResult(RESULT_OK,new Intent().putExtra("qr",code));finish();}});
                }catch(Exception e){view.postDelayed(()->{if(cam==camera)next();},130);}
            });
        });
    }
}
