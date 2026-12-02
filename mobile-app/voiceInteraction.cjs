'use strict';

const STATES = Object.freeze(['idle', 'listening', 'processing', 'speaking', 'cancelled', 'error']);

const transitions = {
  idle: ['listening', 'processing', 'speaking', 'error'],
  listening: ['processing', 'cancelled', 'error', 'idle'],
  processing: ['idle', 'speaking', 'cancelled', 'error'],
  speaking: ['idle', 'listening', 'cancelled', 'error'],
  cancelled: ['idle', 'listening', 'processing', 'speaking', 'error'],
  error: ['idle', 'listening', 'processing', 'speaking', 'cancelled'],
};

function initialVoiceState() { return { state: 'idle', message: '' }; }

function transitionVoiceState(current, next, message = '') {
  if (!STATES.includes(next)) throw new Error(`Unknown voice state: ${next}`);
  if (current.state !== next && !transitions[current.state]?.includes(next)) {
    throw new Error(`Invalid voice state transition: ${current.state} -> ${next}`);
  }
  return { state: next, message };
}

function normalizeCommand(transcript) {
  return String(transcript || '')
    .normalize('NFC')
    .toLocaleLowerCase()
    .replace(/[’‘]/g, "'")
    .replace(/[?!.,;:]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

const COMMANDS = new Map([
  ['what is in front of me', { action: 'ask', prompt: 'Describe what is in front of me, including nearby objects and any visible text.' }],
  ['ask about this image', { action: 'ask' }],
  ['start environmental awareness', { action: 'awareness-start' }],
  ['start object detection', { action: 'awareness-start' }],
  ['stop environmental awareness', { action: 'awareness-stop' }],
  ['stop object detection', { action: 'awareness-stop' }],
  ['retrieve memories', { action: 'recall' }],
  ['what did you see earlier', { action: 'recall' }],
  ['check for obstacles', { action: 'obstacle' }],
  ['check for nearby obstacles', { action: 'obstacle' }],
  ['look for obstacles', { action: 'obstacle' }],
  ['describe my surroundings', { action: 'describe' }],
  ['read this text', { action: 'read' }],
  ['read the text', { action: 'read' }],
  ['repeat that', { action: 'repeat' }],
  ['repeat my last answer', { action: 'repeat' }],
  ['repeat the last answer', { action: 'repeat' }],
  ['stop speaking', { action: 'stop' }],
  ['stop talking', { action: 'stop' }],
  ['save this', { action: 'save' }],
  ['what did i see earlier', { action: 'recall' }],
  ['help', { action: 'help' }],
  ['help me', { action: 'help' }],
  ['switch to french', { action: 'language', language: 'fr' }],
  ['switch to english', { action: 'language', language: 'en' }],
  ["démarre la détection de l'environnement", { action: 'awareness-start' }],
  ["active la détection de l'environnement", { action: 'awareness-start' }],
  ["arrête la détection de l'environnement", { action: 'awareness-stop' }],
  ["désactive la détection de l'environnement", { action: 'awareness-stop' }],
  ['retrouve mes souvenirs', { action: 'recall' }],
  ['pose une question sur cette image', { action: 'ask' }],
  ["qu'est-ce qu'il y a devant moi", { action: 'ask', prompt: 'Décrivez ce qui se trouve devant moi, y compris les objets proches et le texte visible.' }],
  ["vérifie s'il y a des obstacles", { action: 'obstacle' }],
  ['cherche les obstacles', { action: 'obstacle' }],
  ["décris ce qui m'entoure", { action: 'describe' }],
  ["lis ce texte", { action: 'read' }],
  ['lis le texte', { action: 'read' }],
  ['répète ça', { action: 'repeat' }],
  ['répète la dernière réponse', { action: 'repeat' }],
  ['arrête de parler', { action: 'stop' }],
  ['enregistre ça', { action: 'save' }],
  ["qu'est-ce que j'ai vu tout à l'heure", { action: 'recall' }],
  ['aide-moi', { action: 'help' }],
  ["m'aider", { action: 'help' }],
  ['aide', { action: 'help' }],
  ['passe en français', { action: 'language', language: 'fr' }],
  ['passe en anglais', { action: 'language', language: 'en' }],
]);

function routeVoiceCommand(transcript) {
  const phrase = normalizeCommand(transcript);
  const command = COMMANDS.get(phrase);
  if (command) return { ...command };
  const polite = phrase
    .replace(/^(?:(?:please|hey oraya|could you|can you|would you|will you)\s+)+/u, '')
    .replace(/\s+(?:please|if you can|for me)$/u, '')
    .replace(/^(?:s'il vous plaît,?\s*|s'il te plaît,?\s*|pourrais-tu me dire\s+|peux-tu me dire\s+|pourrais-tu\s+|peux-tu\s+|est-ce que tu peux\s+)/u, '');
  const politeCommand = COMMANDS.get(polite);
  if (politeCommand) return { ...politeCommand };
  if (!polite.includes(' ') || /^(?:what|where|who|when|why|how) (?:is|are|do|does|did|can|could|should|would|many|much)$/u.test(polite)) return { action: 'unclear' };
  if (/^(?:read (?:this|that|it|what it says|the (?:words|writing)(?: on .+)?)|lis (?:ceci|cela|ce qui est écrit))$/u.test(polite)) return { action: 'read' };
  if (/^(what|where|who|when|why|how|is|are|can you|could you|describe|what's|whats)\b/u.test(polite)) return { action: 'ask', prompt: phrase };
  const englishQuestion = polite.replace(/^(?:tell me|i want to know|i'd like to know)\s+/u, '');
  if (/^(what|where|who|when|why|how|is|are|what's|whats)\b/u.test(englishQuestion)) return { action: 'ask', prompt: phrase };
  if (/^(?:qu'est-ce|que|quel|quelle|quels|quelles|où|qui|quand|pourquoi|comment|est-ce|décris|ce qui|ce que|ce qu)/u.test(polite)) return { action: 'ask', prompt: phrase };
  const frenchQuestion = polite.replace(/^(?:je veux savoir|je voudrais savoir)\s+/u, '');
  if (/^(?:dis-moi|dites-moi|je veux savoir|je voudrais savoir)\b/u.test(polite) && /^(?:qu'est-ce|que|quel|quelle|quels|quelles|où|qui|quand|pourquoi|comment|ce qui|ce que|ce qu)/u.test(frenchQuestion)) return { action: 'ask', prompt: phrase };
  return { action: 'unclear' };
}

module.exports = { STATES, initialVoiceState, transitionVoiceState, normalizeCommand, routeVoiceCommand };
