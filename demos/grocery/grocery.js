import { PRODUCTS, money, cleanCart, setQuantity, totals } from './cart-engine.mjs';
const $ = selector => document.querySelector(selector);
const STORAGE_KEY = 'chetan-grocery-demo-v1';
let cart = {};
try { cart = cleanCart(JSON.parse(localStorage.getItem(STORAGE_KEY))); } catch { /* Storage is optional. */ }
let category = 'all';
let fulfilment = 'delivery';
let toastTimer;
const dialog = $('#checkout-dialog');
function notify(message) {
  clearTimeout(toastTimer);
  $('#toast').textContent = message;
  $('#toast').classList.add('show');
  toastTimer = setTimeout(() => $('#toast').classList.remove('show'),3500);
}
function save() { try { localStorage.setItem(STORAGE_KEY,JSON.stringify(cart)); } catch { /* In-memory cart still works. */ } }
function renderProducts() {
  const query = $('#search').value.trim().toLowerCase();
  let products = PRODUCTS.filter(p => (category === 'all' || p.category === category) && (p.name+' '+p.category).toLowerCase().includes(query));
  const sort = $('#sort').value;
  if (sort === 'price-low') products.sort((a,b) => a.price-b.price);
  if (sort === 'price-high') products.sort((a,b) => b.price-a.price);
  if (sort === 'name') products.sort((a,b) => a.name.localeCompare(b.name));
  // Product records are fixed local data; user search text is never inserted into markup.
  $('#products').innerHTML = products.map(p => `<article class="product-card"><div class="product-photo" role="img" aria-label="${p.name}" style="--photo-x:${p.x}%;--photo-y:${p.y}%"></div><div class="product-info"><span class="product-category">${p.category}</span><h2>${p.name}</h2><p class="product-unit">${p.unit}</p><div class="product-bottom"><span class="price">${money(p.price)}</span><button class="add-button" data-add="${p.id}" aria-label="Add ${p.name}" ${(cart[p.id]||0)>=p.stock?'disabled':''}>${(cart[p.id]||0)>=p.stock?'Limit reached':'+ Add'}</button></div><p class="stock-note">Demo stock: ${p.stock} · In basket: ${cart[p.id]||0}</p></div></article>`).join('');
  $('#result-count').textContent = `${products.length} product${products.length===1?'':'s'}`;
  $('#empty').hidden = products.length > 0;
}
function renderCart() {
  const lines = PRODUCTS.filter(p => cart[p.id]);
  const result = totals(cart,fulfilment);
  $('#basket-count').textContent = result.count;
  $('#cart-item-count').textContent = `${result.count} item${result.count===1?'':'s'}`;
  $('#cart-lines').innerHTML = lines.length ? lines.map(p => `<div class="cart-line"><div><strong>${p.name}</strong><p>${money(p.price)} each</p><div class="quantity"><button data-change="${p.id}" data-delta="-1" aria-label="Decrease ${p.name}">−</button><span aria-label="Quantity">${cart[p.id]}</span><button data-change="${p.id}" data-delta="1" aria-label="Increase ${p.name}" ${cart[p.id]>=p.stock?'disabled':''}>+</button></div></div><div><span class="line-total">${money(p.price*cart[p.id])}</span><button class="remove" data-remove="${p.id}" aria-label="Remove ${p.name}">Remove</button></div></div>`).join('') : '<div class="empty-cart"><span aria-hidden="true">＋</span>Your basket is waiting.<br>Add something fresh to get started.</div>';
  $('#subtotal').textContent = money(result.subtotal);
  $('#delivery-label').textContent = fulfilment === 'pickup' ? 'Pickup' : 'Delivery';
  $('#delivery-total').textContent = result.delivery ? money(result.delivery) : 'Free';
  $('#total').textContent = money(result.total);
  $('#checkout').disabled = !result.count;
  $('#delivery-progress').value = Math.min(result.subtotal,5000);
  $('#delivery-message').textContent = fulfilment === 'pickup' ? 'Pickup is always free in this demo.' : result.subtotal >= 5000 ? 'Your basket qualifies for free demo delivery.' : `${money(5000-result.subtotal)} away from free delivery.`;
}
function update() { save(); renderProducts(); renderCart(); }
document.addEventListener('click',event => {
  const add = event.target.closest('[data-add]');
  if (add) {
    const product = PRODUCTS.find(p => p.id === add.dataset.add);
    cart = setQuantity(cart,product.id,(cart[product.id]||0)+1);
    update(); notify(`${product.name} added to your basket.`);
    $(`[data-add="${product.id}"]`)?.focus();
  }
  const change = event.target.closest('[data-change]');
  if (change) {
    const id = change.dataset.change, delta = Number(change.dataset.delta);
    cart = setQuantity(cart,id,(cart[id]||0)+delta); update();
    ($(`[data-change="${id}"][data-delta="${delta}"]:not(:disabled)`) || $(`[data-change="${id}"]`) || $('#cart-title')).focus();
  }
  const remove = event.target.closest('[data-remove]');
  if (remove) { cart = setQuantity(cart,remove.dataset.remove,0); update(); notify('Item removed from your basket.'); }
});
document.querySelectorAll('[data-category]').forEach(button => button.addEventListener('click',() => {
  category = button.dataset.category;
  document.querySelectorAll('[data-category]').forEach(b => {b.classList.toggle('active',b===button);b.setAttribute('aria-pressed',String(b===button));});
  renderProducts();
}));
$('#search').addEventListener('input',renderProducts);
$('#sort').addEventListener('change',renderProducts);
$('#reset-search').addEventListener('click',() => {$('#search').value='';document.querySelector('[data-category="all"]').click();$('#search').focus();});
document.querySelectorAll('[name="fulfilment"]').forEach(radio => radio.addEventListener('change',() => {fulfilment=radio.value;renderCart();}));
$('#checkout').addEventListener('click',() => {
  const result = totals(cart,fulfilment);
  if (!result.count) return;
  $('#checkout-title').textContent = 'Review your basket.';
  $('#checkout-summary').innerHTML = PRODUCTS.filter(p=>cart[p.id]).map(p=>`<p><span>${p.name} × ${cart[p.id]}</span><strong>${money(p.price*cart[p.id])}</strong></p>`).join('')+`<p><span>${fulfilment==='pickup'?'Pickup':'Demo delivery'}</span><strong>${money(result.delivery)}</strong></p><hr><p><strong>Total</strong><strong>${money(result.total)}</strong></p>`;
  $('#confirm-order').hidden = false;
  $('.close-checkout').textContent = 'Keep shopping';
  dialog.showModal();
});
$('#confirm-order').addEventListener('click',() => {
  const result = totals(cart,fulfilment);
  if (!result.count) return;
  $('#checkout-title').textContent = 'Demo order complete.';
  $('#checkout-summary').innerHTML = `<p class="receipt-note">You checked out ${result.count} item${result.count===1?'':'s'} for <strong>${money(result.total)}</strong> using ${fulfilment}.</p><p class="receipt-note">Nothing was charged or ordered. Your basket has been cleared so you can try again.</p>`;
  $('#confirm-order').hidden = true;
  $('.close-checkout').textContent = 'Back to the market';
  $('.close-checkout').focus();
  cart = {}; update();
});
document.querySelectorAll('.close,.close-checkout').forEach(button=>button.addEventListener('click',()=>dialog.close()));
dialog.addEventListener('close',()=>{ if (!$('#checkout').disabled) $('#checkout').focus(); else $('#search').focus(); });
renderProducts();renderCart();
