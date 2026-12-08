package ru.fotomag.wificonnect;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Insets;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.net.wifi.WifiNetworkSuggestion;
import android.os.Bundle;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.util.ArrayList;

/**
 * One-purpose, no-permissions FotoMag AGFA network provisioning.
 * No Internet, location, contact, storage or background network access.
 * Android must ask the user to approve saving the Wi-Fi network.
 */
public final class MainActivity extends Activity {
    private static final String SSID = "AGFA";
    private static final String PASSWORD = "00001111";
    private static final String SITE = "https://screamble123h.github.io/fotomag-print-hub/";
    private static final String STATE_REQUEST = "agfa.request";
    private static final String STATE_MESSAGE = "agfa.message";
    private static final String STATE_FROM_SITE = "agfa.fromSite";
    private static final int ADD_AGFA = 114;
    private static final int DARK = Color.rgb(21, 21, 21);
    private static final int YELLOW = Color.rgb(255, 212, 62);
    private TextView message;
    private Button connectButton;
    private Button returnButton;
    private WifiRequestState request;
    private boolean openedFromSite;

    @Override protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(DARK);
        getWindow().setNavigationBarColor(DARK);
        request = WifiRequestState.restore(savedInstanceState == null
                ? null : savedInstanceState.getString(STATE_REQUEST));
        openedFromSite = savedInstanceState == null ? isSiteConnectIntent(getIntent())
                : savedInstanceState.getBoolean(STATE_FROM_SITE, false);
        showUserInterface();
        renderState();
        if (savedInstanceState != null && savedInstanceState.containsKey(STATE_MESSAGE)) {
            message.setText(savedInstanceState.getString(STATE_MESSAGE));
        }
        if (savedInstanceState == null && isSiteConnectIntent(getIntent())) {
            getWindow().getDecorView().post(this::requestSystemWifiApproval);
        }
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        if (isSiteConnectIntent(intent)) {
            openedFromSite = true;
            updateReturnLabel();
            getWindow().getDecorView().post(this::requestSystemWifiApproval);
        }
    }

    @Override protected void onSaveInstanceState(Bundle outState) {
        outState.putString(STATE_REQUEST, request.stage().name());
        outState.putString(STATE_MESSAGE, message.getText().toString());
        outState.putBoolean(STATE_FROM_SITE, openedFromSite);
        super.onSaveInstanceState(outState);
    }

    private boolean isSiteConnectIntent(Intent intent) {
        return intent != null && WifiRequestState.isSiteConnectRequest(
                intent.getAction(), intent.getDataString());
    }

    private int dp(int n) {
        return (int) (getResources().getDisplayMetrics().density * n + .5f);
    }

    private TextView label(String text, int sp, int color, boolean bold) {
        TextView view = new TextView(this);
        view.setText(text);
        view.setTextColor(color);
        view.setTextSize(sp);
        view.setTypeface(Typeface.DEFAULT, bold ? Typeface.BOLD : Typeface.NORMAL);
        view.setGravity(Gravity.CENTER);
        return view;
    }

    private void showUserInterface() {
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(DARK);
        scroll.setOnApplyWindowInsetsListener((view, insets) -> {
            Insets bars = insets.getInsets(WindowInsets.Type.systemBars()
                    | WindowInsets.Type.displayCutout());
            view.setPadding(bars.left, bars.top, bars.right, bars.bottom);
            return insets;
        });
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setGravity(Gravity.CENTER);
        col.setPadding(dp(25), dp(40), dp(25), dp(40));
        col.addView(label("FotoMag", 37, YELLOW, true));
        TextView heading = label("Бесплатный Wi-Fi", 25, Color.WHITE, true);
        heading.setAccessibilityHeading(true);
        LinearLayout.LayoutParams headParams = new LinearLayout.LayoutParams(-1,-2);
        headParams.topMargin = dp(19);
        col.addView(heading, headParams);
        TextView intro = label("Сеть AGFA. Пароль вводить не нужно. Для новой сети подтвердите добавление. Если сеть уже сохранена, выберите AGFA в системном списке.", 16,
                Color.rgb(228,222,205), false);
        LinearLayout.LayoutParams introParams = new LinearLayout.LayoutParams(-1,-2);
        introParams.topMargin = dp(15);
        col.addView(intro,introParams);

        connectButton = new Button(this);
        connectButton.setAllCaps(false);
        connectButton.setText("Подключить AGFA");
        connectButton.setTextColor(DARK);
        connectButton.setTextSize(18);
        connectButton.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        GradientDrawable background = new GradientDrawable();
        background.setColor(YELLOW);
        background.setCornerRadius(dp(18));
        connectButton.setBackground(background);
        connectButton.setMinHeight(dp(60));
        connectButton.setPadding(dp(12), dp(12), dp(12), dp(12));
        LinearLayout.LayoutParams buttonParams = new LinearLayout.LayoutParams(-1,-2);
        buttonParams.topMargin=dp(27);
        col.addView(connectButton,buttonParams);
        connectButton.setOnClickListener(v -> requestSystemWifiApproval());

        message = label("Приложение не запрашивает разрешений на файлы, контакты или местоположение.",
                14, Color.rgb(209,206,195), false);
        message.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        LinearLayout.LayoutParams msgParams = new LinearLayout.LayoutParams(-1,-2);
        msgParams.topMargin = dp(20);
        col.addView(message,msgParams);
        Button settings = secondaryButton("Открыть настройки Wi-Fi");
        settings.setOnClickListener(v -> openWifiSettings());
        LinearLayout.LayoutParams settingsParams = new LinearLayout.LayoutParams(-1,-2);
        settingsParams.topMargin = dp(18);
        col.addView(settings, settingsParams);
        returnButton = secondaryButton("");
        updateReturnLabel();
        returnButton.setOnClickListener(v -> returnToSite());
        LinearLayout.LayoutParams returnParams = new LinearLayout.LayoutParams(-1,-2);
        returnParams.topMargin = dp(8);
        col.addView(returnButton, returnParams);
        scroll.addView(col);
        setContentView(scroll);
        scroll.requestApplyInsets();
    }

    private Button secondaryButton(String text) {
        Button button = new Button(this);
        button.setAllCaps(false);
        button.setText(text);
        button.setTextSize(16);
        button.setTextColor(Color.WHITE);
        button.setMinHeight(dp(48));
        button.setPadding(dp(12), dp(12), dp(12), dp(12));
        GradientDrawable background = new GradientDrawable();
        background.setColor(Color.rgb(48, 48, 48));
        background.setCornerRadius(dp(12));
        button.setBackground(background);
        return button;
    }

    private void updateReturnLabel() {
        returnButton.setText(openedFromSite ? "Вернуться к заказу" : "Открыть сайт FotoMag");
    }

    private void openWifiSettings() {
        try {
            startActivity(new Intent(Settings.ACTION_WIFI_SETTINGS));
        } catch (ActivityNotFoundException | SecurityException ex) {
            message.setText("Откройте настройки Wi-Fi телефона вручную. Сеть AGFA, пароль 00001111.");
        }
    }

    private void chooseSavedNetwork() {
        message.setText("Выберите AGFA в системном списке сетей. Пароль уже сохранён. После выбора вернитесь к заказу.");
        try {
            // I2407 / Android 16 probe: the legacy WIFI panel listed AGFA but did not switch;
            // the Internet panel connected after user selection. This is device-specific evidence.
            // The panel lets the user select the saved network. It takes no SSID and
            // returns no connection result; opening or closing it proves no connectivity.
            startActivity(new Intent(Settings.Panel.ACTION_INTERNET_CONNECTIVITY));
        } catch (ActivityNotFoundException | SecurityException ex) {
            openWifiSettings();
        }
    }

    private void returnToSite() {
        if (openedFromSite) {
            // Return to the existing browser activity; do not reload its order or open a new tab.
            finish();
            return;
        }
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(SITE))
                    .addCategory(Intent.CATEGORY_BROWSABLE));
        } catch (ActivityNotFoundException | SecurityException ex) {
            message.setText("Не удалось открыть браузер. Вернитесь к сайту FotoMag через список приложений телефона.");
        }
    }

    private void renderState() {
        boolean waiting = request.stage() == WifiRequestState.Stage.WAITING;
        connectButton.setEnabled(!waiting);
        connectButton.setAlpha(waiting ? 0.6f : 1f);
        connectButton.setText(request.shouldChooseSavedNetwork()
                ? "Выбрать AGFA" : "Подключить AGFA");
        String text;
        switch (request.stage()) {
            case WAITING:
                text = "Подтвердите сеть AGFA в системном окне Android.";
                break;
            case SAVED:
                text = "Настройки AGFA сохранены. Android запускает подключение. Если интернет не появился, откройте настройки Wi-Fi.";
                break;
            case EXISTS:
                text = "AGFA уже сохранена. Нажмите «Выбрать AGFA», затем AGFA в системном списке сетей. Пароль вводить не нужно.";
                break;
            case CANCELLED:
                text = "Вы отменили добавление сети. Подключение не подтверждено. Можно попробовать снова.";
                break;
            case FAILED:
                text = "Android не сохранил сеть AGFA. Повторите попытку или откройте настройки Wi-Fi.";
                break;
            case UNCONFIRMED:
                text = "Android не подтвердил сохранение AGFA. Откройте настройки Wi-Fi и проверьте сеть.";
                break;
            case UNAVAILABLE:
                text = "Не удалось открыть добавление сети. Откройте настройки Wi-Fi: сеть AGFA, пароль 00001111.";
                break;
            default:
                text = "Нажмите «Подключить AGFA». Подтвердите добавление новой сети или выберите AGFA в системном списке, если она уже сохранена.";
        }
        message.setText(text);
    }

    private void requestSystemWifiApproval() {
        if (request.shouldChooseSavedNetwork()) {
            chooseSavedNetwork();
            return;
        }
        if (!request.begin()) return;
        renderState();
        try {
            WifiNetworkSuggestion suggestion = new WifiNetworkSuggestion.Builder()
                    .setSsid(SSID)
                    .setWpa2Passphrase(PASSWORD)
                    .build();
            ArrayList<WifiNetworkSuggestion> networks = new ArrayList<>();
            networks.add(suggestion);
            Intent add = new Intent(Settings.ACTION_WIFI_ADD_NETWORKS);
            add.putParcelableArrayListExtra(Settings.EXTRA_WIFI_NETWORK_LIST, networks);
            // Starting the intent does not require package visibility. A resolveActivity()
            // pre-check can incorrectly hide a working system handler on Android 11+.
            startActivityForResult(add, ADD_AGFA);
        } catch (IllegalArgumentException | ActivityNotFoundException | SecurityException ex) {
            request.unavailable();
            renderState();
        }
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode,resultCode,data);
        if (requestCode != ADD_AGFA) return;
        ArrayList<Integer> results = null;
        try {
            if (data != null) {
                results = data.getIntegerArrayListExtra(Settings.EXTRA_WIFI_NETWORK_RESULT_LIST);
            }
        } catch (RuntimeException ignored) {
            // Missing or malformed system data must never become a success message.
        }
        boolean showPicker = request.complete(resultCode, results);
        renderState();
        // Only a fresh EXISTS result opens the picker automatically. State rendering,
        // Back, recreation and duplicate callbacks must never reopen it.
        if (showPicker) chooseSavedNetwork();
    }
}
