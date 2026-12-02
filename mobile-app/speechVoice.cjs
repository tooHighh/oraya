'use strict';

function localeForLanguage(language) { return language === 'fr' ? 'fr-FR' : 'en-US'; }

function chooseVoice(voices, language) {
  const locale = localeForLanguage(language).toLowerCase();
  const candidates = (voices || []).filter((voice) => String(voice.language || '').toLowerCase() === locale);
  return candidates.find((voice) => voice.quality === 'Enhanced') || candidates[0] || null;
}

function optionsForLanguage(language, voices, options = {}) {
  const voice = chooseVoice(voices, language);
  return { ...options, language: localeForLanguage(language), ...(voice ? { voice: voice.identifier } : {}) };
}

module.exports = { localeForLanguage, chooseVoice, optionsForLanguage };
