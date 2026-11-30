// The web version is a single page (public/index.html): the pre-rendered "static" output of Expo SDK 58 comes out without the
// script tags that start the app.
// Same as app.json, except the "/m" web base path (needed only for the build the website serves) is applied
// only when WEB_BASE=/m is set (see "build:web"), so `npm run web` and Expo Go work from the normal root.
const config = require('./app.json');
module.exports = () => {
  const expo = { ...config.expo, experiments: { ...config.expo.experiments }, web: { ...config.expo.web } };
  if (process.env.WEB_BASE) expo.experiments.baseUrl = process.env.WEB_BASE;
  else delete expo.experiments.baseUrl;
  expo.web.output = 'single';
  return { expo };
};
