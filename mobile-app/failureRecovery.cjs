'use strict';

const RETRYABLE_CODES = new Set(['network_unavailable', 'backend_timeout', 'backend_unavailable', 'database_unavailable', 'provider_timeout']);

function recoveryMessage(error, language = 'en') {
  const code = error?.code || '';
  const status = error?.status || 0;
  const isFrench = language === 'fr';
  if (code === 'provider_quota') return isFrench ? 'Quota Gemini atteint. Réessayez plus tard; la lecture locale et la mémoire restent disponibles.' : 'Gemini quota reached. Try again later; on-device reading and saved history remain available.';
  if (code === 'semantic_busy' || code.startsWith('semantic_')) return isFrench ? 'La recherche par sens est indisponible. Essayez la recherche par texte.' : 'Meaning search is unavailable. Try text search instead.';
  if (status === 429) return isFrench ? 'Trop de demandes. Attendez un instant et réessayez.' : 'Too many requests. Wait a moment and retry.';
  if (code === 'provider_timeout' || code === 'timeout' || status === 408 || status === 504) return isFrench ? 'La demande a expiré. Vérifiez la connexion et réessayez; la lecture locale reste disponible.' : 'The request timed out. Check the connection and retry; on-device reading is still available.';
  if (code === 'database' || code === 'database_unavailable' || code === 'unavailable') return isFrench ? 'La base de données est indisponible. Réessayez plus tard; la lecture OCR sur le téléphone continue.' : 'The database is unavailable. Retry later; on-phone OCR still works.';
  if (code === 'provider_network' || code === 'network_unavailable' || error?.name === 'TypeError') return isFrench ? 'Connexion réseau indisponible. Vérifiez le Wi-Fi ou Internet et réessayez.' : 'Network connection unavailable. Check Wi-Fi or Internet and retry.';
  if (code === 'backend_timeout') return isFrench ? 'Le serveur Oraya ne répond pas. Vérifiez-le puis réessayez.' : 'The Oraya server is not responding. Check it and retry.';
  if (code === 'aborted' || error?.name === 'AbortError') return isFrench ? 'Demande arrêtée. Revenez au premier plan et relancez-la.' : 'Request stopped. Return to Oraya and start it again.';
  if (code === 'session_expired') return isFrench ? 'Session Oraya interrompue. Reconnectez-vous dans les réglages; la lecture locale continue.' : 'Oraya session ended. Reconnect in Settings; on-device reading still works.';
  if (status >= 500 || code === 'unavailable') return isFrench ? 'Le service Oraya est temporairement indisponible. Réessayez; l’OCR local continue.' : 'Oraya service is temporarily unavailable. Retry; on-device OCR still works.';
  return '';
}

function shouldRetryAutomatically() { return false; } // Never replay capture, save, or paid-provider requests implicitly.

module.exports = { RETRYABLE_CODES, recoveryMessage, shouldRetryAutomatically };
