package ru.fotomag.wificonnect;

import static android.app.Activity.RESULT_CANCELED;
import static android.app.Activity.RESULT_OK;
import static android.content.Intent.ACTION_MAIN;
import static android.content.Intent.ACTION_VIEW;
import static android.provider.Settings.ADD_WIFI_RESULT_ADD_OR_UPDATE_FAILED;
import static android.provider.Settings.ADD_WIFI_RESULT_ALREADY_EXISTS;
import static android.provider.Settings.ADD_WIFI_RESULT_SUCCESS;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import org.junit.Test;

/** No emulator is needed: these tests exercise result handling and lifecycle state. */
public final class WifiRequestStateTest {
    private WifiRequestState complete(int activityResult, List<?> results) {
        WifiRequestState request = WifiRequestState.restore(null);
        assertTrue(request.begin());
        request.complete(activityResult, results);
        return request;
    }

    @Test public void successRequiresTheSingleSubmittedNetworkToBeSaved() {
        assertEquals(WifiRequestState.Stage.SAVED, complete(RESULT_OK,
                Collections.singletonList(ADD_WIFI_RESULT_SUCCESS)).stage());
    }

    @Test public void acceptedDialogCanStillMeanSavingFailed() {
        assertEquals(WifiRequestState.Stage.FAILED, complete(RESULT_OK,
                Collections.singletonList(ADD_WIFI_RESULT_ADD_OR_UPDATE_FAILED)).stage());
    }

    @Test public void existingNetworkDoesNotImplyNewConnection() {
        assertEquals(WifiRequestState.Stage.EXISTS, complete(RESULT_OK,
                Collections.singletonList(ADD_WIFI_RESULT_ALREADY_EXISTS)).stage());
    }

    @Test public void existingResultRequestsThePickerOnlyOnce() {
        WifiRequestState request = WifiRequestState.restore(null);
        assertTrue(request.begin());
        assertTrue(request.complete(RESULT_OK,
                Collections.singletonList(ADD_WIFI_RESULT_ALREADY_EXISTS)));
        assertEquals(WifiRequestState.Stage.EXISTS, request.stage());
        assertFalse(request.complete(RESULT_OK,
                Collections.singletonList(ADD_WIFI_RESULT_ALREADY_EXISTS)));
        assertFalse(request.complete(RESULT_OK,
                Collections.singletonList(ADD_WIFI_RESULT_SUCCESS)));
        assertEquals(WifiRequestState.Stage.EXISTS, request.stage());
    }

    @Test public void savedNetworkButtonChoosesInsteadOfResubmittingTheNetwork() {
        WifiRequestState request = complete(RESULT_OK,
                Collections.singletonList(ADD_WIFI_RESULT_ALREADY_EXISTS));
        assertTrue(request.shouldChooseSavedNetwork());
        assertFalse(request.begin());
        assertEquals(WifiRequestState.Stage.EXISTS, request.stage());
    }

    @Test public void restoringExistsDoesNotRequestAnotherAutomaticPicker() {
        WifiRequestState original = complete(RESULT_OK,
                Collections.singletonList(ADD_WIFI_RESULT_ALREADY_EXISTS));
        WifiRequestState restored = WifiRequestState.restore(original.stage().name());
        // A later explicit button action can open the picker, but a repeated callback cannot.
        assertTrue(restored.shouldChooseSavedNetwork());
        assertFalse(restored.complete(RESULT_OK,
                Collections.singletonList(ADD_WIFI_RESULT_ALREADY_EXISTS)));
        assertFalse(restored.begin());
        assertEquals(WifiRequestState.Stage.EXISTS, restored.stage());
    }

    @Test public void onlyAnExpectedExistingNetworkResultCanRequestThePicker() {
        WifiRequestState untouched = WifiRequestState.restore(null);
        assertFalse(untouched.complete(RESULT_OK,
                Collections.singletonList(ADD_WIFI_RESULT_ALREADY_EXISTS)));
        for (List<?> results : Arrays.asList(null, Collections.emptyList(),
                Collections.singletonList(ADD_WIFI_RESULT_SUCCESS),
                Collections.singletonList(ADD_WIFI_RESULT_ADD_OR_UPDATE_FAILED),
                Collections.singletonList("2"), Collections.singletonList(9876))) {
            WifiRequestState request = WifiRequestState.restore(null);
            assertTrue(request.begin());
            assertFalse(request.complete(RESULT_OK, results));
            assertFalse(request.shouldChooseSavedNetwork());
        }
        WifiRequestState cancelled = WifiRequestState.restore(null);
        assertTrue(cancelled.begin());
        assertFalse(cancelled.complete(RESULT_CANCELED,
                Collections.singletonList(ADD_WIFI_RESULT_ALREADY_EXISTS)));
        assertFalse(cancelled.shouldChooseSavedNetwork());
    }

    @Test public void missingMalformedOrExtraResultsNeverBecomeSuccess() {
        List<List<?>> incomplete = Arrays.asList(null, Collections.emptyList(),
                Collections.singletonList(null), Collections.singletonList("0"),
                Collections.singletonList(9876),
                Arrays.asList(ADD_WIFI_RESULT_SUCCESS, ADD_WIFI_RESULT_SUCCESS));
        for (List<?> results : incomplete) {
            assertEquals(WifiRequestState.Stage.UNCONFIRMED,
                    complete(RESULT_OK, results).stage());
        }
    }

    @Test public void cancelledDialogCannotBeOverriddenBySuccessExtras() {
        assertEquals(WifiRequestState.Stage.CANCELLED, complete(RESULT_CANCELED,
                Collections.singletonList(ADD_WIFI_RESULT_SUCCESS)).stage());
    }

    @Test public void unknownActivityResultNeverBecomesSuccess() {
        assertEquals(WifiRequestState.Stage.UNCONFIRMED, complete(53,
                Collections.singletonList(ADD_WIFI_RESULT_SUCCESS)).stage());
    }

    @Test public void doubleTapOrSecondDeepLinkKeepsOneSystemRequest() {
        WifiRequestState request = WifiRequestState.restore(null);
        assertTrue(request.begin());
        assertFalse(request.begin());
        assertEquals(WifiRequestState.Stage.WAITING, request.stage());
    }

    @Test public void recreationKeepsPendingRequestAndAcceptsItsResult() {
        WifiRequestState old = WifiRequestState.restore(null);
        old.begin();
        WifiRequestState recreated = WifiRequestState.restore(old.stage().name());
        assertFalse(recreated.begin());
        recreated.complete(RESULT_OK, Collections.singletonList(ADD_WIFI_RESULT_SUCCESS));
        assertEquals(WifiRequestState.Stage.SAVED, recreated.stage());
        assertEquals(WifiRequestState.Stage.SAVED,
                WifiRequestState.restore(recreated.stage().name()).stage());
    }

    @Test public void cancellationAndLaunchFailureAllowAnExplicitRetry() {
        WifiRequestState cancelled = complete(RESULT_CANCELED, null);
        assertTrue(cancelled.begin());
        cancelled.unavailable();
        assertEquals(WifiRequestState.Stage.UNAVAILABLE, cancelled.stage());
        assertTrue(cancelled.begin());
    }

    @Test public void duplicateAndUnsolicitedCallbacksCannotRewriteState() {
        WifiRequestState untouched = WifiRequestState.restore(null);
        untouched.complete(RESULT_OK, Collections.singletonList(ADD_WIFI_RESULT_SUCCESS));
        assertEquals(WifiRequestState.Stage.READY, untouched.stage());
        WifiRequestState failed = complete(RESULT_OK,
                Collections.singletonList(ADD_WIFI_RESULT_ADD_OR_UPDATE_FAILED));
        failed.complete(RESULT_OK, Collections.singletonList(ADD_WIFI_RESULT_SUCCESS));
        assertEquals(WifiRequestState.Stage.FAILED, failed.stage());
    }

    @Test public void unknownSavedStateReturnsToReadyWithoutClaimingSuccess() {
        assertEquals(WifiRequestState.Stage.READY, WifiRequestState.restore("CONNECTED").stage());
        assertEquals(WifiRequestState.Stage.READY, WifiRequestState.restore("").stage());
    }

    @Test public void onlyExactSiteLinkStartsAutomaticProvisioning() {
        assertTrue(WifiRequestState.isSiteConnectRequest(ACTION_VIEW, "fotomagwifi://connect"));
        for (String uri : Arrays.asList(null, "", "https://fotomagwifi/connect",
                "fotomagwifi://connect?ssid=other", "fotomagwifi://connect#anything",
                "fotomagwifi://connect/path", "fotomagwifi://connect/",
                "fotomagwifi://connect.evil", "fotomagwifi://user@connect")) {
            assertFalse(WifiRequestState.isSiteConnectRequest(ACTION_VIEW, uri));
        }
        assertFalse(WifiRequestState.isSiteConnectRequest(ACTION_MAIN, "fotomagwifi://connect"));
        assertFalse(WifiRequestState.isSiteConnectRequest(null, "fotomagwifi://connect"));
    }
}
