// Only presentation and product selection. Portal authorizes every request.
(() => {
  if (window.top !== window || location.protocol !== 'https:') return;
  const observer = new MutationObserver(() => {
    if (document.documentElement) {
      document.documentElement.style.setProperty('display', 'none', 'important');
      observer.disconnect();
    }
  });
  observer.observe(document, { childList: true, subtree: true });
  sessionStorage.removeItem('cxDesktop');
  document.addEventListener('DOMContentLoaded', () => {
    observer.disconnect();
    let product;
    try {
      product = JSON.parse(document.getElementById('cx-product-identity').textContent);
    } catch {}
    if (product?.product_key !== 'unified-community' || product.edition !== 'Community' ||
        product.version !== '5.1.5') {
      document.body.textContent = '请核对社区版产品及版本。Check the Community product and version.';
    } else {
      const actions = document.getElementById('authActions');
      if (actions) actions.textContent = location.origin;
      document.getElementById('desktopChannels')?.remove();
      document.getElementById('desktopWorkspace')?.remove();
    }
    document.documentElement.style.removeProperty('display');
  }, { once: true });
})();
