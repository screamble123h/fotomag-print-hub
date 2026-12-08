package ru.fotomag.wificonnect;

import static android.app.Activity.RESULT_CANCELED;
import static android.app.Activity.RESULT_OK;
import static android.content.Intent.ACTION_VIEW;
import static android.provider.Settings.ADD_WIFI_RESULT_ADD_OR_UPDATE_FAILED;
import static android.provider.Settings.ADD_WIFI_RESULT_ALREADY_EXISTS;
import static android.provider.Settings.ADD_WIFI_RESULT_SUCCESS;

import java.util.List;

/** State of the single AGFA settings request, never a statement about connectivity. */
final class WifiRequestState {
    enum Stage { READY, WAITING, SAVED, EXISTS, CANCELLED, FAILED, UNCONFIRMED, UNAVAILABLE }

    private Stage stage;

    private WifiRequestState(Stage stage) {
        this.stage = stage;
    }

    static WifiRequestState restore(String savedStage) {
        if (savedStage != null) {
            try {
                return new WifiRequestState(Stage.valueOf(savedStage));
            } catch (IllegalArgumentException ignored) {
                // An older or invalid saved value must not imply a successful request.
            }
        }
        return new WifiRequestState(Stage.READY);
    }

    static boolean isSiteConnectRequest(String action, String uri) {
        return ACTION_VIEW.equals(action) && "fotomagwifi://connect".equals(uri);
    }

    Stage stage() {
        return stage;
    }

    boolean shouldChooseSavedNetwork() {
        return stage == Stage.EXISTS;
    }

    boolean begin() {
        // An unchanged saved network is not reconnected by another ADD_NETWORKS request.
        if (stage == Stage.WAITING || shouldChooseSavedNetwork()) return false;
        stage = Stage.WAITING;
        return true;
    }

    void unavailable() {
        stage = Stage.UNAVAILABLE;
    }

    /** Returns a one-time request to show the picker for a newly received EXISTS result. */
    boolean complete(int activityResult, List<?> networkResults) {
        // Ignore an unsolicited or repeated callback instead of overwriting a result.
        if (stage != Stage.WAITING) return false;
        if (activityResult == RESULT_CANCELED) {
            stage = Stage.CANCELLED;
            return false;
        }
        if (activityResult != RESULT_OK || networkResults == null
                || networkResults.size() != 1 || !(networkResults.get(0) instanceof Integer)) {
            stage = Stage.UNCONFIRMED;
            return false;
        }
        int result = (Integer) networkResults.get(0);
        if (result == ADD_WIFI_RESULT_SUCCESS) {
            stage = Stage.SAVED;
        } else if (result == ADD_WIFI_RESULT_ALREADY_EXISTS) {
            stage = Stage.EXISTS;
            return true;
        } else if (result == ADD_WIFI_RESULT_ADD_OR_UPDATE_FAILED) {
            stage = Stage.FAILED;
        } else {
            stage = Stage.UNCONFIRMED;
        }
        return false;
    }
}
