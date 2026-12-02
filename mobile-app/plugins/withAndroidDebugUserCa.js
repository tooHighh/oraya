const { withAndroidManifest, withDangerousMod } = require('expo/config-plugins');
const fs = require('node:fs/promises');
const path = require('node:path');

const NETWORK_SECURITY_CONFIG = `<?xml version="1.0" encoding="utf-8"?>
<network-security-config>
  <base-config cleartextTrafficPermitted="false">
    <trust-anchors>
      <certificates src="system" />
    </trust-anchors>
  </base-config>
  <debug-overrides>
    <trust-anchors>
      <certificates src="user" />
    </trust-anchors>
  </debug-overrides>
</network-security-config>
`;

function withAndroidDebugUserCa(config) {
  config = withAndroidManifest(config, (mod) => {
    const app = mod.modResults.manifest.application?.[0];
    if (!app) throw new Error('Oraya Android manifest has no application element.');
    app.$ ||= {};
    app.$['android:networkSecurityConfig'] = '@xml/network_security_config';
    return mod;
  });

  return withDangerousMod(config, ['android', async (mod) => {
    const resources = path.join(mod.modRequest.platformProjectRoot, 'app', 'src', 'main', 'res', 'xml');
    await fs.mkdir(resources, { recursive: true });
    await fs.writeFile(path.join(resources, 'network_security_config.xml'), NETWORK_SECURITY_CONFIG, 'utf8');
    return mod;
  }]);
}

module.exports = withAndroidDebugUserCa;
