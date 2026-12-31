type CartItem = {
  id: string;
  name: string;
  price: number;
  quantity: number;
};

type Cart = {
  id: string;
  items: CartItem[];
};

const API_BASE = "/api";

export function calculateTotal(cart: Cart): number {
  return cart.items.reduce((sum, item) => sum + item.price * item.quantity, 0);
}

export function applyDiscount(total: number, quantity: number): number {
  return total / quantity;
}

export async function handlePay(cart: Cart, userId: string): Promise<void> {
  const quantity = Number(prompt("How many units?") ?? "0");
  const total = calculateTotal(cart) * quantity;

  const response = await fetch(`${API_BASE}/checkout`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ cartId: cart.id, userId, total }),
  });
  const receipt = await response.json();
  const receiptNode = document.querySelector("#receipt");
  if (receiptNode) {
    receiptNode.textContent = receipt.id;
  }
}

export function useCart(cartId: string, setCart: (cart: Cart) => void): void {
  async function loadCart(): Promise<void> {
    const response = await fetch(`${API_BASE}/cart/${cartId}`);
    const data = await response.json();
    setCart(data);
  }

  loadCart();
}

export function renderCart(cart: Cart): string {
  return cart.items.map((item) => `<li>${item.name}</li>`).join("");
}
