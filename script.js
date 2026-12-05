let pizzas = [];
let cart = [];
let activeFilter = "all";
const menuGrid = document.getElementById("menuGrid");
const menuStatus = document.getElementById("menuStatus");
const cartPanel = document.getElementById("cartPanel");
const overlay = document.getElementById("overlay");
const authDialog = document.getElementById("authDialog");
const authMessage = document.getElementById("authMessage");
const orderDialog = document.getElementById("orderDialog");
const orderMessage = document.getElementById("orderMessage");
const authButton = document.getElementById("authButton");
let currentUser = null;

function escapeHtml(value){
  return String(value).replace(/[&<>"']/g,character=>({
    "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"
  })[character]);
}
function renderMenu(){
  const visiblePizzas = activeFilter === "all" ? pizzas : pizzas.filter(p => p.category === activeFilter);
  menuGrid.innerHTML = visiblePizzas.map(p => `
    <article class="pizza-card">
      <div class="pizza-image">${escapeHtml(p.emoji)}<span class="diet-badge ${p.category === "veg" ? "veg" : "nonveg"}">${p.category === "veg" ? "Vegetarian" : "Non-vegetarian"}</span></div>
      <div class="pizza-info">
        <h3>${escapeHtml(p.name)}</h3><p>${escapeHtml(p.description)}</p>
        <div class="card-bottom"><span class="price">₹${p.price}</span>
        <button class="add-button" type="button" data-add-pizza="${p.id}">Add +</button></div>
      </div>
    </article>`).join("");
}
async function loadMenu(){
  menuStatus.textContent = "Loading menu…";
  try{
    const result = await apiRequest("/api/menu");
    pizzas = result.pizzas;
    menuStatus.textContent = "";
    renderMenu();
  }catch(error){
    menuStatus.textContent = `${error.message} Check the Supabase project setup and database schema.`;
  }
}
document.querySelectorAll(".filter-button").forEach(button=>{
  button.addEventListener("click",()=>{
    activeFilter = button.dataset.filter;
    document.querySelectorAll(".filter-button").forEach(filterButton=>{
      const selected = filterButton === button;
      filterButton.classList.toggle("active",selected);
      filterButton.setAttribute("aria-pressed",String(selected));
    });
    renderMenu();
  });
});
menuGrid.addEventListener("click",event=>{
  const button = event.target.closest("[data-add-pizza]");
  if(button) addToCart(Number(button.dataset.addPizza));
});
function addToCart(id){
  const pizza = pizzas.find(item=>item.id === id);
  if(!pizza) return;
  const item = cart.find(x => x.id === id);
  if(item) item.qty++; else cart.push({...pizza,qty:1});
  renderCart();
}
function removeFromCart(id){cart = cart.filter(x => x.id !== id);renderCart();}
function renderCart(){
  const count = cart.reduce((sum,x)=>sum+x.qty,0);
  const total = cart.reduce((sum,x)=>sum+x.price*x.qty,0);
  document.getElementById("cartCount").textContent = count;
  document.getElementById("cartTotal").textContent = `₹${total}`;
  document.getElementById("orderTotal").textContent = `₹${total}`;
  const cartItems = document.getElementById("cartItems");
  cartItems.innerHTML = cart.length ? cart.map(x=>`
    <div class="cart-line"><div><strong>${escapeHtml(x.name)}</strong><small>₹${x.price} × ${x.qty}</small></div>
    <button class="remove" type="button" data-remove-pizza="${x.id}">Remove</button></div>`).join("") : '<p class="empty">Your cart is empty.</p>';
}
document.getElementById("cartItems").addEventListener("click",event=>{
  const button = event.target.closest("[data-remove-pizza]");
  if(button) removeFromCart(Number(button.dataset.removePizza));
});
function openCart(){cartPanel.classList.add("open");overlay.classList.add("show");}
function closeCart(){cartPanel.classList.remove("open");overlay.classList.remove("show");}
document.getElementById("cartButton").addEventListener("click",openCart);
document.getElementById("closeCart").addEventListener("click",closeCart);
overlay.addEventListener("click",closeCart);
document.getElementById("checkoutButton").addEventListener("click",()=>{
  if(!cart.length){alert("Please add a pizza to your cart first.");return;}
  if(!currentUser){
    showAuthDialog("login");
    setAuthMessage("Log in before placing an order.");
    closeCart();
    return;
  }
  document.getElementById("customerName").value = currentUser.name;
  orderMessage.textContent = "";
  closeCart();
  orderDialog.showModal();
});

function setAuthMessage(message){authMessage.textContent = message;}
function setCurrentUser(user){
  currentUser = user;
  authButton.textContent = user ? `Log out (${user.name})` : "Log in";
  document.getElementById("ordersNav").hidden = !user;
  document.getElementById("ordersSection").hidden = !user;
}
async function apiRequest(path, body){
  let response;
  try{
    response = await fetch(path, {
      method: body ? "POST" : "GET",
      headers: body ? {"Content-Type":"application/json"} : {},
      body: body ? JSON.stringify(body) : undefined
    });
  }catch(error){
    throw new Error("Cannot reach the app server. Start it with `py -3 server.py`.");
  }
  let result;
  try{
    result = await response.json();
  }catch(error){
    throw new Error("The app server returned an invalid response.");
  }
  if(!response.ok) throw new Error(result.error || result.message || "Request failed.");
  return result;
}
function showAuthDialog(view){
  document.getElementById("loginView").hidden = view !== "login";
  document.getElementById("registerView").hidden = view !== "register";
  document.getElementById("authTitle").textContent = view === "login" ? "Log in" : "Create account";
  setAuthMessage("");
  if(!authDialog.open) authDialog.showModal();
  const firstInput = authDialog.querySelector(`#${view === "login" ? "loginEmail" : "registerName"}`);
  firstInput.focus();
}
authButton.addEventListener("click",async()=>{
  if(!currentUser){showAuthDialog("login");return;}
  try{
    await apiRequest("/api/auth/logout",{});
    setCurrentUser(null);
    document.getElementById("ordersList").replaceChildren();
  }catch(error){
    showAuthDialog("login");
    setAuthMessage(error.message);
  }
});
document.getElementById("closeAuth").addEventListener("click",()=>authDialog.close());
document.getElementById("showRegister").addEventListener("click",()=>showAuthDialog("register"));
document.getElementById("showLogin").addEventListener("click",()=>showAuthDialog("login"));
document.getElementById("loginForm").addEventListener("submit",async(event)=>{
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  try{
    const result = await apiRequest("/api/auth/login",{
      email:form.get("email"),
      password:form.get("password")
    });
    setCurrentUser(result.user);
    authDialog.close();
    event.currentTarget.reset();
    await loadOrders();
  }catch(error){
    setAuthMessage(error.message);
  }
});
document.getElementById("registerForm").addEventListener("submit",async(event)=>{
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  try{
    const result = await apiRequest("/api/auth/register",{
      name:form.get("name"),
      email:form.get("email"),
      password:form.get("password")
    });
    if(result.confirmation_required){
      setAuthMessage(result.message);
      event.currentTarget.reset();
      return;
    }
    setCurrentUser(result.user);
    authDialog.close();
    event.currentTarget.reset();
    await loadOrders();
  }catch(error){
    setAuthMessage(error.message);
  }
});
authDialog.addEventListener("click",event=>{
  if(event.target === authDialog) authDialog.close();
});

function renderOrders(orders){
  const ordersList = document.getElementById("ordersList");
  if(!orders.length){
    ordersList.innerHTML = '<p class="empty">No orders yet. Choose a pizza to get started.</p>';
    return;
  }
  ordersList.innerHTML = orders.map(order=>{
    const items = order.order_items.map(item=>
      `${escapeHtml(item.pizzas.name)} × ${escapeHtml(item.quantity)}`
    ).join(", ");
    const date = escapeHtml(new Date(order.created_at).toLocaleString());
    const cancelButton = order.status === "pending"
      ? `<button class="order-cancel" type="button" data-cancel-order="${escapeHtml(order.id)}">Cancel order</button>`
      : "";
    return `<article class="order-card">
      <div class="order-card-header"><div><h3>Order ${escapeHtml(order.id.slice(0,8))}</h3><span class="order-status">${escapeHtml(order.status.replaceAll("_"," "))}</span></div>${cancelButton}</div>
      <p>${items}</p><p>${escapeHtml(order.delivery_address)}</p><p>${date} · Total ₹${escapeHtml(order.total)}</p>
    </article>`;
  }).join("");
}
async function loadOrders(){
  const status = document.getElementById("ordersStatus");
  status.textContent = "Loading orders…";
  try{
    const result = await apiRequest("/api/orders");
    renderOrders(result.orders);
    status.textContent = "";
  }catch(error){
    status.textContent = error.message;
  }
}
document.getElementById("ordersList").addEventListener("click",async event=>{
  const button = event.target.closest("[data-cancel-order]");
  if(!button) return;
  try{
    await apiRequest("/api/orders/cancel",{order_id:button.dataset.cancelOrder});
    await loadOrders();
  }catch(error){
    document.getElementById("ordersStatus").textContent = error.message;
  }
});
document.getElementById("orderForm").addEventListener("submit",async event=>{
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  try{
    const result = await apiRequest("/api/orders",{
      customer_name:form.get("customer_name"),
      delivery_address:form.get("delivery_address"),
      items:cart.map(item=>({pizza_id:item.id,quantity:item.qty}))
    });
    cart = [];
    renderCart();
    orderDialog.close();
    event.currentTarget.reset();
    await loadOrders();
    document.getElementById("ordersStatus").textContent = `Order ${result.order_id.slice(0,8)} placed successfully.`;
    document.getElementById("ordersSection").scrollIntoView({behavior:"smooth"});
  }catch(error){
    orderMessage.textContent = error.message;
  }
});
document.getElementById("closeOrder").addEventListener("click",()=>orderDialog.close());
orderDialog.addEventListener("click",event=>{
  if(event.target === orderDialog) orderDialog.close();
});

apiRequest("/api/auth/me").then(async result=>{
  setCurrentUser(result.user);
  if(result.user) await loadOrders();
}).catch(error=>{
  setAuthMessage(error.message);
});
loadMenu();
renderCart();
