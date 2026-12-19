import { CameraView, useCameraPermissions } from "expo-camera";
import { useRef } from "react";
import { Linking, StyleSheet, View } from "react-native";
import { Btn2, Button, T } from "../../ui/kit";
import { Sheet } from "../../ui/Sheet";

/** The check-in code inside a scanned link (…/games/12/check-in?code=…), or the raw text. */
export function codeFromScan(data: string): string {
  const match = /[?&]code=([^&#]+)/.exec(data);
  return match ? decodeURIComponent(match[1]) : data.trim();
}

/** Reads another player's check-in QR code with the camera. */
export function QrScanner({ onCode, onClose }: { onCode: (code: string) => void; onClose: () => void }) {
  const [permission, ask] = useCameraPermissions();
  const done = useRef(false);

  return (
    <Sheet title="QRコードを読み取る" onClose={onClose}>
      {!permission ? null : permission.granted ? (
        <View style={s.frame}>
          <CameraView
            style={StyleSheet.absoluteFill}
            facing="back"
            barcodeScannerSettings={{ barcodeTypes: ["qr"] }}
            onBarcodeScanned={({ data }) => {
              // The camera keeps reporting the same code; act on the first one only.
              if (done.current) return;
              done.current = true;
              onCode(codeFromScan(data));
            }}
          />
        </View>
      ) : permission.canAskAgain ? (
        <>
          <T muted>QRコードを読み取るために、カメラの使用を許可してください。</T>
          <Button title="カメラを許可する" onPress={ask} />
        </>
      ) : (
        <>
          <T muted>カメラの使用が許可されていません。設定アプリからSportMateのカメラを許可してください。</T>
          <Button title="設定を開く" onPress={() => Linking.openSettings()} />
        </>
      )}
      <Btn2 block title="閉じる" onPress={onClose} />
    </Sheet>
  );
}

const s = StyleSheet.create({
  frame: { width: "100%", aspectRatio: 1, borderRadius: 18, overflow: "hidden", backgroundColor: "#000" },
});
