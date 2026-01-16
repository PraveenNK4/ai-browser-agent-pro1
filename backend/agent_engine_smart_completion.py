    def _check_step_completion_smart(self, step: str, history: list, page_text: str, url: str):
        """Smart step completion detection based on strong evidence"""
        step_lower = step.lower()
        
        # 1. LOGIN - Check if we're on inventory/products page
        if 'login' in step_lower or 'log in' in step_lower:
            if '/inventory' in url or 'products' in url.lower():
                return True
            # Also check if we see product listings in page text
            if 'products' in page_text.lower() and any(action.get('action') == 'click' and 'login' in action.get('selector', '') for action in history[-3:]):
                return True
        
        # 2. SORT/FILTER - Check if select action was performed
        if ('sort' in step_lower or 'filter' in step_lower) and ('price' in step_lower or 'name' in step_lower):
            # Look for recent select action
            for action in history[-2:]:
                if action.get('action') == 'select' and action.get('result') == 'success':
                    return True
        
        # 3. ADD TO CART - Check cart badge count
        if 'add' in step_lower and 'cart' in step_lower:
            # Extract expected count from step (e.g., "first two items" = 2)
            import re
            numbers = re.findall(r'\b(one|two|three|four|five|1|2|3|4|5|first two|first three)\b', step_lower)
            expected_count = 0
            if numbers:
                num_map = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 
                          'first two': 2, 'first three': 3, '1': 1, '2': 2, '3': 3, '4': 4, '5': 5}
                expected_count = num_map.get(numbers[0], 0)
            
            # Check for cart badge in page text
            if expected_count > 0:
                # Look for cart badge with the expected number
                cart_patterns = [f'shopping_cart_badge">{expected_count}', f'cart-badge">{expected_count}', 
                               f'cart badge: {expected_count}', f'({expected_count})']
                if any(pattern in page_text.lower() for pattern in cart_patterns):
                    return True
            
            # Fallback: Check if we clicked add-to-cart buttons
            add_clicks = sum(1 for action in history if action.get('action') == 'click' 
                           and 'add-to-cart' in action.get('selector', '').lower() 
                           and action.get('result') == 'success')
            if expected_count > 0 and add_clicks >= expected_count:
                return True
        
        # 4. OPEN CART / VERIFY CART - Check if we're on cart page
        if ('open' in step_lower or 'verify' in step_lower) and 'cart' in step_lower:
            if '/cart' in url or 'your-cart' in url.lower():
                # Also verify we clicked the cart link recently
                for action in history[-2:]:
                    if action.get('action') == 'click' and 'cart' in action.get('selector', '').lower():
                        return True
        
        # 5. LOGOUT - Check if we're back on login page
        if 'logout' in step_lower or 'log out' in step_lower:
            # Check if we're on login page or see login form
            if url.endswith('/') or '/login' in url or 'saucedemo.com/' == url:
                return True
            # Check for login form elements in page text
            if 'login-button' in page_text.lower() or 'username' in page_text.lower():
                # Make sure we clicked logout recently
                for action in history[-3:]:
                    if action.get('action') == 'click' and 'logout' in action.get('selector', '').lower():
                        return True
        
        return False
