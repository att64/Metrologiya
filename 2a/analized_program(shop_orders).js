function shippingCost(weight, zone) {
    let cost = 0;
    switch (zone) {
        case "local":      cost = weight * 2;   break;
        case "regional":   cost = weight * 5;   break;
        case "international": cost = weight * 12; break;
        default:           cost = weight * 8;
    }
    return cost;
}

function discountRate(total, isVip) {
    let rate = 0;
    if (total >= 1000) {
        rate = 0.15;
    } else if (total >= 500) {
        rate = 0.10;
    } else if (total >= 200) {
        rate = 0.05;
    } else if (isVip) {
        rate = 0.03;
    } else {
        rate = 0;
    }
    return rate;
}

function countExpensive(items, limit) {
    let n = 0;
    for (let i = 0; i < items.length; i++) {
        if (items[i].price > limit) {
            n = n + 1;
        }
    }
    return n;
}

function stockTotal(stock) {
    let sum = 0;
    let rest = stock;
    while (rest > 0) {
        sum = sum + (rest % 7);
        rest = Math.floor(rest / 7);
    }
    return sum;
}

function waitCycles(load) {
    let x = load;
    let cycles = 0;
    do {
        if (x % 2 === 0) {
            x = x / 2;
        } else {
            x = x - 1;
        }
        cycles = cycles + 1;
    } while (x > 0);
    return cycles;
}

function sumByCategory(pricesByCategory) {
    let total = 0;
    for (let category in pricesByCategory) {
        if (pricesByCategory[category] > 100) {
            total = total + pricesByCategory[category];
        }
    }
    return total;
}

function sumCart(cart) {
    let total = 0;
    for (let price of cart) {
        total = total + price;
    }
    return total;
}

function processOrders(orders) {
    let revenue = 0;
    let processed = 0;

    for (let i = 0; i < orders.length; i++) {
        const order = orders[i];
        const rate = discountRate(order.total, order.vip);
        if (order.total >= 200) {
            processed = processed + 1;
            switch (order.zone) {
                case "local":
                    revenue = revenue + order.total * (1 - rate);
                    break;
                case "regional": {
                    let parts = 0;
                    while (parts < 3) {
                        revenue = revenue + stockTotal(order.total);
                        parts = parts + 1;
                    }
                    break;
                }
                default:
                    revenue = revenue + 1;
            }
        } else if (order.total >= 100) {
            revenue = revenue + waitCycles(order.total);
        } else {
            revenue = revenue - 1;
        }
    }

    const expensive = countExpensive(orders, 300);
    if (expensive > processed / 2) {
        console.log("Много дорогих заказов");
    } else {
        console.log("Дорогих заказов немного");
    }
    console.log(revenue);
}

const orders = [
    { total: 900,  zone: "local",         vip: true  },
    { total: 450,  zone: "regional",      vip: false },
    { total: 150,  zone: "international", vip: false },
    { total: 80,   zone: "local",         vip: true  },
];

processOrders(orders);
