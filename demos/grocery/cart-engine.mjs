// All monetary values are integer sen, avoiding floating-point rounding errors.
export const PRODUCTS = Object.freeze([
  { id:'apples', name:'Royal Gala apples', category:'Fruit', unit:'Pack of 3', price:890, stock:8, x:0, y:0 },
  { id:'bananas', name:'Golden bananas', category:'Fruit', unit:'1 bunch · approx. 600 g', price:650, stock:10, x:50, y:0 },
  { id:'broccoli', name:'Fresh broccoli', category:'Vegetables', unit:'1 crown · approx. 300 g', price:790, stock:6, x:100, y:0 },
  { id:'carrots', name:'Crunchy carrots', category:'Vegetables', unit:'1 bunch · approx. 500 g', price:490, stock:12, x:0, y:100 },
  { id:'eggs', name:'Brown eggs', category:'Dairy & eggs', unit:'Box of 6', price:980, stock:8, x:50, y:100 },
  { id:'milk', name:'Fresh whole milk', category:'Dairy & eggs', unit:'1 litre', price:850, stock:6, x:100, y:100 }
]);
export const money = sen => new Intl.NumberFormat('en-MY',{style:'currency',currency:'MYR'}).format(sen / 100);
export function cleanCart(input) {
  const safe = {};
  if (!input || typeof input !== 'object' || Array.isArray(input)) return safe;
  for (const product of PRODUCTS) {
    const value = input[product.id];
    if (Number.isInteger(value) && value > 0) safe[product.id] = Math.min(value, product.stock);
  }
  return safe;
}
export function setQuantity(cart,id,quantity) {
  const product = PRODUCTS.find(item => item.id === id);
  if (!product || !Number.isInteger(quantity)) return cleanCart(cart);
  const next = cleanCart(cart);
  if (quantity <= 0) delete next[id];
  else next[id] = Math.min(quantity, product.stock);
  return next;
}
export function totals(cart,fulfilment='delivery') {
  const safe = cleanCart(cart);
  const subtotal = PRODUCTS.reduce((sum,item) => sum + item.price * (safe[item.id] || 0),0);
  const count = Object.values(safe).reduce((a,b) => a+b,0);
  const delivery = !count || fulfilment === 'pickup' || subtotal >= 5000 ? 0 : 590;
  return { subtotal, count, delivery, total:subtotal+delivery };
}
