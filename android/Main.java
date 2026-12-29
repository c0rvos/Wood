package app.wood.companion;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.os.BatteryManager;
import android.speech.RecognizerIntent;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.*;
import android.os.Bundle;
import android.view.*;
import android.webkit.*;
import android.widget.FrameLayout;
import java.io.*;
import java.net.*;
import java.security.MessageDigest;
import java.security.cert.*;
import java.util.concurrent.*;
import javax.net.ssl.*;
import org.json.*;
import static java.nio.charset.StandardCharsets.UTF_8;

public class Main extends Activity {
    private WebView web;
    private WebView lab;
    private FrameLayout root;
    private volatile boolean workspace;
    private boolean openAlerts;
    private final ExecutorService workers=Executors.newFixedThreadPool(5);
    private final ConcurrentMap<String,HttpsURLConnection> requests=new ConcurrentHashMap<>();
    private ValueCallback<android.net.Uri[]> chooser;
    private byte[] download;
    private SharedPreferences link;
    private final ExecutorService queue=Executors.newSingleThreadExecutor();
    private volatile boolean visible;
    private AlertDialog review;
    private String reviewing="";

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        link=getSharedPreferences("pair",MODE_PRIVATE);
        root=new FrameLayout(this);
        openAlerts="app.wood.REMINDERS".equals(getIntent().getAction());
        root.setBackgroundColor(0xff16152b);
        root.setOnApplyWindowInsetsListener((v,i)->{
            if(android.os.Build.VERSION.SDK_INT>=30){
                Insets p=i.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout()|WindowInsets.Type.ime());
                root.setPadding(p.left,p.top,p.right,p.bottom);
            }
            return i;
        });
        web=new WebView(this);
        root.addView(web);
        setContentView(root);
        web.setBackgroundColor(0xff16152b);
        WebSettings s=web.getSettings();
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setBlockNetworkLoads(true);
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setSaveFormData(false);
        web.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return true;}
            @Override public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest r){
                android.net.Uri uri=r.getUrl();
                if(!"https".equals(uri.getScheme())||!"wood.invalid".equals(uri.getAuthority()))return null;
                String path=uri.getPath();
                if("/".equals(path))path="/index.html";
                if(path==null||path.contains("..")||!path.matches("/[a-zA-Z0-9_./@-]+"))return null;
                String ext=MimeTypeMap.getFileExtensionFromUrl(path);
                String mime=ext.equals("js")?"text/javascript":ext.equals("woff2")?"font/woff2":
                    MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext);
                try{
                    WebResourceResponse res=new WebResourceResponse(mime,"UTF-8",getAssets().open("workspace"+path));
                    res.setResponseHeaders(java.util.Collections.singletonMap("Content-Security-Policy",
                        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self' blob:; frame-src 'none'; object-src 'none'; base-uri 'none'"));
                    return res;
                }catch(IOException e){return null;}
            }
        });
        web.setWebChromeClient(new WebChromeClient(){
            @Override public boolean onShowFileChooser(WebView w,ValueCallback<android.net.Uri[]> callback,FileChooserParams params){
                if(chooser!=null||!visible)return false;
                chooser=callback;
                startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*")
                    .addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true),6);
                return true;
            }
        });
        web.addJavascriptInterface(new Bridge(),"Phone");
        web.loadUrl("file:///android_asset/index.html");
    }
    @Override public void onResume(){
        super.onResume();visible=true;
        if(workspace)Reminders.update(this,null);
        js("window.resumeSync?.()");
    }
    @Override protected void onNewIntent(Intent intent){
        super.onNewIntent(intent);
        if("app.wood.REMINDERS".equals(intent.getAction())){
            if(workspace)js("window.dispatchEvent(new CustomEvent('wood-panel',{detail:'notifications'}))");
            else openAlerts=true;
        }
    }
    @Override public void onPause(){visible=false;super.onPause();}
    @Override protected void onDestroy(){queue.shutdownNow();workers.shutdownNow();if(lab!=null)lab.destroy();web.destroy();super.onDestroy();}
    void js(String script){runOnUiThread(()->{if(!isDestroyed())web.evaluateJavascript(script,null);});}
    void shell(String script){runOnUiThread(()->{if(!isDestroyed())(lab==null?web:lab).evaluateJavascript(script,null);});}
    void error(String text){
        if(workspace&&lab==null)runOnUiThread(()->android.widget.Toast.makeText(this,text,android.widget.Toast.LENGTH_LONG).show());
        else shell("window.problem("+JSONObject.quote(text)+")");
    }
    void unpair(){
        link.edit().clear().apply();
        Reminders.update(this,new JSONArray());
        runOnUiThread(()->{
            if(isDestroyed())return;
            new Bridge().closeLab();
            workspace=false;
            web.loadUrl("file:///android_asset/index.html");
            web.clearHistory();
        });
    }
    void respond(String id,int status,String data){
        js("window.woodResponse?.('"+id+"',"+status+","+JSONObject.quote(data)+")");
    }
    void shared(String id,String method,String route,String body){
        HttpsURLConnection conn=null;
        try{
            if(route.startsWith("v1/mobile?")&&method.equals("GET")){
                String ack=android.net.Uri.parse("https://wood.invalid/"+route).getQueryParameter("ack");
                JSONObject req=new JSONObject().put("action","sync").put("workspace",true)
                    .put("version",ack).put("tools",true);
                int battery=getSystemService(BatteryManager.class).getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
                if(battery>=0&&battery<=100)req.put("battery",battery);
                JSONObject data=call(req);
                JSONObject item=data.optJSONObject("request");data.remove("request");
                runOnUiThread(()->review(item));
                if(data.has("alarms"))Reminders.update(this,data.getJSONArray("alarms"));
                data.remove("alarms");
                respond(id,200,"application/json");
                respond(id,0,android.util.Base64.encodeToString(data.toString().getBytes(UTF_8),android.util.Base64.NO_WRAP));
                respond(id,0,"");return;
            }
            conn=connection(link.getString("host",""),link.getString("pin",""),link.getString("token",""),"/workspace/"+route);
            requests.put(id,conn);
            conn.setReadTimeout(route.equals("v1/images")?315000:95000);
            conn.setRequestProperty("X-Wood-Method",method);
            writeBody(conn,body);
            int status=conn.getResponseCode();
            // Only /sync decides whether the pairing is still valid. A denied
            // operation in the workspace must not reset a valid session.
            respond(id,status,conn.getContentType());
            try(InputStream input=status>=400?conn.getErrorStream():conn.getInputStream()){
                byte[] part=new byte[32768];
                int n;
                while(input!=null&&(n=input.read(part))!=-1){
                    if(!requests.containsKey(id))return;
                    if(n>0)respond(id,0,android.util.Base64.encodeToString(part,0,n,android.util.Base64.NO_WRAP));
                }
            }
            respond(id,0,"");
        }catch(SecurityException e){respond(id,-1,"");if(route.startsWith("v1/mobile?"))unpair();}
        catch(Exception e){respond(id,-1,"");}
        finally{requests.remove(id);if(conn!=null)conn.disconnect();}
    }

    public final class Bridge {
        @JavascriptInterface public void openApp(){runOnUiThread(()->{
            if(!linked()||!code().isEmpty()||workspace)return;
            workspace=true;
            web.loadUrl("https://wood.invalid/"+(openAlerts?"#notifications":""));
            openAlerts=false;
            if(android.os.Build.VERSION.SDK_INT>=33&&!link.getBoolean("asked",false)){
                link.edit().putBoolean("asked",true).apply();
                if(checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED)
                    requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS},2);
            }
        });}
        @JavascriptInterface public void scratchpad(){runOnUiThread(()->{
            if(lab!=null)return;
            lab=new WebView(Main.this);
            lab.getSettings().setJavaScriptEnabled(true);
            lab.getSettings().setAllowFileAccess(false);
            lab.getSettings().setAllowContentAccess(false);
            lab.getSettings().setBlockNetworkLoads(true);
            lab.setWebViewClient(new WebViewClient(){
                @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return true;}
            });
            lab.addJavascriptInterface(this,"Phone");
            root.addView(lab);lab.loadUrl("file:///android_asset/index.html#lab");
        });}
        @JavascriptInterface public void closeLab(){runOnUiThread(()->{
            if(lab!=null){root.removeView(lab);lab.destroy();lab=null;}
        });}
        @JavascriptInterface public boolean alerts(){return Reminders.allowed(Main.this);}
        @JavascriptInterface public void enableAlerts(boolean enabled){runOnUiThread(()->{
            Reminders.prefs(Main.this).edit().putBoolean("enabled",enabled).apply();
            if(enabled&&!alerts())startActivity(new Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                .putExtra(android.provider.Settings.EXTRA_APP_PACKAGE,getPackageName()));
            Reminders.update(Main.this,null);
            js("window.dispatchEvent(new Event('wood-reminders'))");
        });}
        @JavascriptInterface public void request(String id,String method,String route,String body){
            if(!id.matches("[0-9a-f-]{36}"))return;
            if(!linked()||!workspace||body.length()>12000000||!method.matches("GET|POST|PATCH|DELETE")||
                !route.matches("v1/[a-zA-Z0-9_/-]+(\\?[^#\\s]*)?")){respond(id,-1,"");return;}
            workers.execute(()->shared(id,method,route,body));
        }
        @JavascriptInterface public void abort(String id){
            HttpsURLConnection conn=requests.remove(id);
            if(conn!=null)workers.execute(conn::disconnect);
        }
        @JavascriptInterface public void disconnect(){queue.execute(()->exchange("{\"action\":\"leave\"}"));}
        @JavascriptInterface public void save(String name,String mime,String content){runOnUiThread(()->{
            if(!visible||download!=null||content.length()>24000000)return;
            download=android.util.Base64.decode(content,android.util.Base64.DEFAULT);
            startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType(mime).putExtra(Intent.EXTRA_TITLE,name),7);
        });}
        @JavascriptInterface public void dictate(){runOnUiThread(()->{
            Intent speech=new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE,true)
                .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS,1);
            try{startActivityForResult(speech,3);}
            catch(ActivityNotFoundException e){error("No Android speech recognizer installed.");}
        });}
        @JavascriptInterface public boolean linked(){return link.contains("token");}
        @JavascriptInterface public String code(){return link.getString("code","");}
        @JavascriptInterface public void scan(){runOnUiThread(()->{
            if(checkSelfPermission(Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED)
                requestPermissions(new String[]{Manifest.permission.CAMERA},1);
            else startActivityForResult(new Intent(Main.this,Scan.class),1);
        });}
        @JavascriptInterface public void image(){runOnUiThread(()->startActivityForResult(
            new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("image/*").addCategory(Intent.CATEGORY_OPENABLE),2));}
        @JavascriptInterface public void pick(boolean lab){runOnUiThread(()->{
            if(visible&&(lab||linked()))startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                .setType("*/*").addCategory(Intent.CATEGORY_OPENABLE),lab?5:4);
        });}
        @JavascriptInterface public void copy(String text){runOnUiThread(()->{
            if(visible&&text.length()<=131072)getSystemService(ClipboardManager.class)
                .setPrimaryClip(ClipData.newPlainText("WOOD",text));
        });}
        @JavascriptInterface public void send(String body){
            if(!visible||body.length()>2800000){error("Offline · Reopen the app and try again.");return;}
            queue.execute(()->exchange(body));
        }
    }

    @Override public void onRequestPermissionsResult(int r,String[] permissions,int[] results){
        if(r==2){Reminders.update(this,null);return;}
        if(results.length>0&&results[0]==PackageManager.PERMISSION_GRANTED)
            startActivityForResult(new Intent(this,Scan.class),1);
        else error("Allow camera access to scan, or open a QR image.");
    }
    @Override protected void onActivityResult(int request,int result,Intent intent){
        if(request==6&&chooser!=null){
            android.net.Uri[] selected=null;
            if(result==RESULT_OK&&intent!=null){
                ClipData clips=intent.getClipData();
                if(clips!=null){
                    selected=new android.net.Uri[clips.getItemCount()];
                    for(int i=0;i<selected.length;i++)selected[i]=clips.getItemAt(i).getUri();
                }else if(intent.getData()!=null)selected=new android.net.Uri[]{intent.getData()};
                if(selected!=null)for(android.net.Uri uri:selected)if(uri==null||!"content".equals(uri.getScheme())){selected=null;break;}
            }
            chooser.onReceiveValue(selected);chooser=null;return;
        }
        if(request==7){
            byte[] bytes=download;download=null;
            if(bytes!=null&&result==RESULT_OK&&intent!=null)queue.execute(()->{
                try(OutputStream out=getContentResolver().openOutputStream(intent.getData())){out.write(bytes);}
                catch(Exception e){runOnUiThread(()->android.widget.Toast.makeText(this,"Could not save file",android.widget.Toast.LENGTH_LONG).show());}
            });
            return;
        }
        if(result!=RESULT_OK||intent==null)return;
        if(request==3){
            java.util.ArrayList<String> words=intent.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
            if(words!=null&&!words.isEmpty())js("window.dictated("+JSONObject.quote(words.get(0))+")");
            return;
        }
        queue.execute(()->{
            try{
                if(request==1){join(intent.getStringExtra("qr"));return;}
                if(request==4||request==5){
                    try{readAttachment(intent.getData(),request==5);}
                    catch(Exception e){shell("window.fileError()");}
                    return;
                }
                BitmapFactory.Options opts=new BitmapFactory.Options();
                opts.inJustDecodeBounds=true;
                try(InputStream input=getContentResolver().openInputStream(intent.getData())){
                    BitmapFactory.decodeStream(input,null,opts);
                }
                opts.inJustDecodeBounds=false;
                opts.inSampleSize=1;
                while(Math.max(opts.outHeight,opts.outWidth)/opts.inSampleSize>1800)opts.inSampleSize*=2;
                try(InputStream input=getContentResolver().openInputStream(intent.getData())){
                    join(Scan.decode(BitmapFactory.decodeStream(input,null,opts)));
                }
            }catch(Exception e){error("Couldn’t read the QR. Try a clear image of just the code.");}
        });
    }
    void readAttachment(android.net.Uri uri,boolean lab)throws Exception{
        if(!"content".equals(uri.getScheme()))throw new IOException();
        String name;
        try(android.database.Cursor cursor=getContentResolver().query(uri,
              new String[]{android.provider.OpenableColumns.DISPLAY_NAME},null,null,null)){
            if(cursor==null||!cursor.moveToFirst())throw new IOException();
            name=cursor.getString(0);
        }
        if(name==null||name.length()>180||name.contains("/")||name.contains("\\"))throw new IOException();
        try(InputStream in=getContentResolver().openInputStream(uri);ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] part=new byte[16384];int n;
            while((n=in.read(part))!=-1){
                if(out.size()+n>(lab?64000:2000000))throw new IOException();
                out.write(part,0,n);
            }
            if(out.size()==0||(!lab&&!link.contains("token")))throw new IOException();
            String data=lab?out.toString("UTF-8"):android.util.Base64.encodeToString(out.toByteArray(),android.util.Base64.NO_WRAP);
            shell("window.fileReady("+JSONObject.quote(name)+","+JSONObject.quote(data)+","+lab+")");
        }
    }
    void join(String qr){
        try{
            String[] fields=qr.split("\\|",-1);
            if(fields.length!=4||!fields[0].equals("wood1")||
               !fields[1].matches("(10\\.|192\\.168\\.|172\\.(1[6-9]|2[0-9]|3[01])\\.)[0-9.]+:[0-9]{1,5}")||
               !fields[2].matches("[a-f0-9]{64}")||!fields[3].matches("[A-Za-z0-9_-]{43}"))
                throw new IllegalArgumentException();
            String[] ip=fields[1].split(":")[0].split("\\.");
            if(ip.length!=4)throw new IllegalArgumentException();
            for(String part:ip)if(!part.matches("0|[1-9][0-9]{0,2}")||Integer.parseInt(part)>255)
                throw new IllegalArgumentException();
            js("window.joining()");
            JSONObject data=post(fields[1],fields[2],fields[3],"{\"action\":\"join\",\"workspace\":true}");
            link.edit().putString("host",fields[1]).putString("pin",fields[2])
                .putString("token",data.getString("token")).putString("code",data.getString("code")).apply();
            js("window.paired()");
        }catch(IllegalArgumentException e){error("Use a WOOD Phone sync QR from your PC.");}
        catch(Exception e){error("Pairing failed. Check Wi-Fi, the Windows firewall and QR expiry.");}
    }
    void exchange(String body){
        boolean leave=false;
        try{
            JSONObject request=new JSONObject(body);
            String action=request.getString("action");
            leave=action.equals("leave");
            if(action.equals("sync")){
                request.put("workspace",true);
                request.put("tools",true);
                int battery=getSystemService(BatteryManager.class).getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
                if(battery>=0&&battery<=100)request.put("battery",battery);
            }else if(!java.util.Arrays.asList("chat","add","toggle","remember","leave","review","analyze").contains(action)){
                throw new BadRequest("Unsupported action.");
            }
            JSONObject data=call(request);
            if(!leave){
                if(action.equals("sync")){
                    JSONObject item=data.optJSONObject("request");
                    data.remove("request");
                    runOnUiThread(()->review(item));
                    if(data.has("alarms"))Reminders.update(this,data.getJSONArray("alarms"));
                }
                if(data.has("version"))link.edit().remove("code").apply();
                shell("window.received("+JSONObject.quote(data.toString())+")");
            }
        }catch(SecurityException e){
            unpair();
        }catch(Exception e){error(e instanceof BadRequest?e.getMessage():"Offline · Check Wi-Fi and keep WOOD open on your PC.");}
        finally{if(leave)unpair();}
    }
    JSONObject call(JSONObject request)throws Exception{
        return post(link.getString("host",""),link.getString("pin",""),link.getString("token",""),request.toString());
    }
    void review(JSONObject item){
        if(isDestroyed()||!visible)return;
        String id=item==null?"":item.optString("id");
        if(id.equals(reviewing))return;
        if(review!=null)review.dismiss();
        reviewing=id;
        if(id.isEmpty())return;
        String title;
        switch(item.optString("tool")){
            case "wifi":title="Open Wi-Fi settings?";break;
            case "camera":title="Open camera?";break;
            case "calculator":title="Open calculator?";break;
            case "calendar":title="Open calendar?";break;
            case "share":title="Open share sheet with this text?";break;
            default:return;
        }
        review=new AlertDialog.Builder(this).setTitle(title)
            .setMessage("Request from your paired PC"+(item.optString("text").isEmpty()?"":"\n\n"+item.optString("text")))
            .setCancelable(false).setNegativeButton("Decline",(d,w)->decide(item,false))
            .setPositiveButton("Allow once",(d,w)->decide(item,true)).create();
        review.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        review.show();
    }
    void decide(JSONObject item,boolean allow){
        queue.execute(()->{
            try{
                JSONObject result=call(new JSONObject().put("action",allow?"accept":"decline").put("request",item.getString("id")));
                if(allow&&item.toString().equals(result.getJSONObject("launch").toString()))
                    runOnUiThread(()->launch(item));
            }catch(Exception e){error("Request cancelled or expired.");}
        });
    }
    void launch(JSONObject item){
        if(!visible||isDestroyed())return;
        Intent intent;
        switch(item.optString("tool")){
            case "wifi":intent=new Intent(android.provider.Settings.ACTION_WIFI_SETTINGS);break;
            case "camera":intent=new Intent(android.provider.MediaStore.INTENT_ACTION_STILL_IMAGE_CAMERA);break;
            case "calculator":intent=Intent.makeMainSelectorActivity(Intent.ACTION_MAIN,Intent.CATEGORY_APP_CALCULATOR);break;
            case "calendar":intent=Intent.makeMainSelectorActivity(Intent.ACTION_MAIN,Intent.CATEGORY_APP_CALENDAR);break;
            case "share":intent=Intent.createChooser(new Intent(Intent.ACTION_SEND).setType("text/plain")
                .putExtra(Intent.EXTRA_TEXT,item.optString("text")),"Share from WOOD");break;
            default:return;
        }
        boolean ok;
        try{startActivity(intent);ok=true;}
        catch(ActivityNotFoundException|SecurityException e){ok=false;error("No compatible app available.");}
        final boolean opened=ok;
        queue.execute(()->{
            try{call(new JSONObject().put("action","result").put("request",item.getString("id")).put("done",opened));}
            catch(Exception ignored){}
        });
    }
    static class BadRequest extends IOException {BadRequest(String reason){super(reason);}}
    static HttpsURLConnection connection(String host,String pin,String token,String path)throws Exception{
        // Only the exact leaf scanned from the desktop is trusted. Keep normal IP SAN checks.
        SSLContext context=SSLContext.getInstance("TLS");
        context.init(null,new TrustManager[]{new X509TrustManager(){
            public X509Certificate[] getAcceptedIssuers(){return new X509Certificate[0];}
            public void checkClientTrusted(X509Certificate[] c,String a)throws CertificateException{throw new CertificateException();}
            public void checkServerTrusted(X509Certificate[] c,String a)throws CertificateException{
                if(c==null||c.length!=1)throw new CertificateException();
                c[0].checkValidity();
                try{
                    byte[] hash=MessageDigest.getInstance("SHA-256").digest(c[0].getEncoded());
                    StringBuilder hex=new StringBuilder();
                    for(byte b:hash)hex.append(String.format(java.util.Locale.ROOT,"%02x",b&255));
                    if(!pin.equals(hex.toString()))throw new CertificateException();
                }catch(java.security.NoSuchAlgorithmException e){throw new CertificateException(e);}
            }
        }},null);
        HttpsURLConnection conn=(HttpsURLConnection)new URL("https://"+host+path).openConnection(Proxy.NO_PROXY);
        conn.setSSLSocketFactory(context.getSocketFactory());
        conn.setConnectTimeout(4500);
        conn.setInstanceFollowRedirects(false);
        conn.setRequestMethod("POST");conn.setDoOutput(true);
        conn.setRequestProperty("Authorization","Bearer "+token);
        conn.setRequestProperty("Content-Type","application/json");
        return conn;
    }
    static void writeBody(HttpsURLConnection conn,String body)throws IOException{
        byte[] bytes=body.getBytes(UTF_8);
        conn.setFixedLengthStreamingMode(bytes.length);
        try(OutputStream out=conn.getOutputStream()){out.write(bytes);}
    }
    static JSONObject post(String host,String pin,String token,String body)throws Exception{
        HttpsURLConnection conn=connection(host,pin,token,"/sync");
        try{
            conn.setReadTimeout(body.contains("\"action\":\"review\"")?47000:body.contains("\"action\":\"analyze\"")?40000:body.contains("\"action\":\"chat\"")?45000:body.length()>50000?22000:12000);
            writeBody(conn,body);
            int status=conn.getResponseCode();
            if(status==403)throw new SecurityException();
            if(status==409)throw new BadRequest("Changed on PC. Check the latest version before retrying.");
            if(status==400)throw new BadRequest("Check the file format, message length and possible credentials.");
            if(status!=200)throw new IOException();
            try(InputStream input=conn.getInputStream();ByteArrayOutputStream buf=new ByteArrayOutputStream()){
                byte[] part=new byte[16384];int n;
                while((n=input.read(part))!=-1){
                    if(buf.size()+n>16000000)throw new BadRequest("This view is too large to load.");
                    buf.write(part,0,n);
                }
                return new JSONObject(buf.toString("UTF-8"));
            }
        }finally{conn.disconnect();}
    }
}
