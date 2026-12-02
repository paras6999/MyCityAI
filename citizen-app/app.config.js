// One app per town. app.json is the Kagal app; APP_CITY=gadhinglaj (eas.json profile
// "gadhinglaj") gives the Gadhinglaj app its own name and Android package, so both can be
// installed on the same phone. Each town gets its updates from its own EAS channel.
const VARIANTS = {
  gadhinglaj: { name: 'MyCityAI Gadhinglaj', package: 'in.mycityai.citizen.gadhinglaj' },
}

module.exports = ({ config }) => {
  const variant = VARIANTS[process.env.APP_CITY ?? '']
  if (!variant) return config
  return {
    ...config,
    name: variant.name,
    android: { ...config.android, package: variant.package },
  }
}
