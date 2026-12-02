export type OrayaMode = 'independent' | 'connected';
export type PhoneModeState = { mode: OrayaMode; viewerConnected: boolean; videoAuthorized: boolean };
export function initialPhoneMode(): PhoneModeState;
export function selectPhoneMode(state: PhoneModeState, mode: OrayaMode): PhoneModeState;
export function viewerChanged(state: PhoneModeState, connected: boolean): PhoneModeState;
export function authorizeVideo(state: PhoneModeState): PhoneModeState;
export function coreFeaturesAvailable(): { camera: true; ocr: true; questions: true; speech: true; memory: true };
