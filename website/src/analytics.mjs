function pagePath({pathname, search, hash}) {
  return pathname + search + hash;
}

export function onRouteDidUpdate({location, previousLocation}) {
  if (!previousLocation || pagePath(location) === pagePath(previousLocation)) {
    return;
  }

  // Wait for the new document title, then check availability at dispatch time.
  setTimeout(() => {
    if (typeof window.gtag !== 'function') {
      return;
    }
    window.gtag('set', 'page_path', pagePath(location));
    window.gtag('event', 'page_view');
  }, 0);
}
