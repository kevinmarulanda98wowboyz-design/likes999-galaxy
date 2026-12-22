import { Capacitor } from "@capacitor/core";
import { AdMob, RewardAdPluginEvents, type AdMobRewardItem } from "@capacitor-community/admob";

export const REWARDED_AD_UNIT_ID = "ca-app-pub-4628365603985976/1178461977";

let initialization: Promise<void> | null = null;

export function nativeRewardedAdsAvailable(): boolean {
  return Capacitor.isNativePlatform() && Capacitor.isPluginAvailable("AdMob");
}

async function initializeAdMob(): Promise<void> {
  if (!nativeRewardedAdsAvailable()) {
    throw new Error("El anuncio recompensado solo está disponible en la app Android.");
  }
  if (!initialization) {
    initialization = AdMob.initialize().catch((error) => {
      initialization = null;
      throw error;
    });
  }
  await initialization;
}

export type NativeRewardedAdResult =
  | { rewarded: true; type: string; amount: number }
  | { rewarded: false; message: string };

export async function showNativeRewardedAd(options: {
  customData: string;
  userId: string;
}): Promise<NativeRewardedAdResult> {
  await initializeAdMob();

  let settled = false;
  let finish: ((result: NativeRewardedAdResult) => void) | null = null;
  let reward: AdMobRewardItem | null = null;
  const result = new Promise<NativeRewardedAdResult>((resolve) => {
    finish = resolve;
  });

  const listeners = await Promise.all([
    AdMob.addListener(RewardAdPluginEvents.Rewarded, (item) => {
      reward = item;
    }),
    AdMob.addListener(RewardAdPluginEvents.Dismissed, () => {
      if (settled) return;
      settled = true;
      finish?.(
        reward
          ? { rewarded: true, type: reward.type, amount: reward.amount }
          : { rewarded: false, message: "Cierra el anuncio antes de completarlo. No se acreditó la recompensa." }
      );
    }),
    AdMob.addListener(RewardAdPluginEvents.FailedToShow, (error) => {
      if (settled) return;
      settled = true;
      finish?.({ rewarded: false, message: error.message || "No se pudo mostrar el anuncio." });
    })
  ]);

  try {
    await AdMob.prepareRewardVideoAd({
      adId: REWARDED_AD_UNIT_ID,
      ssv: {
        customData: options.customData,
        userId: options.userId
      }
    });
    AdMob.showRewardVideoAd().catch((error: unknown) => {
      if (settled) return;
      settled = true;
      finish?.({
        rewarded: false,
        message: error instanceof Error ? error.message : "No se pudo mostrar el anuncio."
      });
    });
    return await result;
  } finally {
    await Promise.all(listeners.map((listener) => listener.remove()));
  }
}
