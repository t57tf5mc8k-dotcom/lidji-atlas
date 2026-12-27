export async function resolve(specifier, context, nextResolve) {
  if (specifier === 'three') return { url: new URL('../../atlas/vendor/three.module.js', import.meta.url).href, shortCircuit: true };
  if (specifier === '../utils/BufferGeometryUtils.js') return { url: new URL('../../atlas/vendor/BufferGeometryUtils.js', import.meta.url).href, shortCircuit: true };
  return nextResolve(specifier, context);
}
