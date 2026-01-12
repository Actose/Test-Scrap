FROM apify/actor-python-playwright:3.11

# Copy all actor files
COPY . ./

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Install Playwright browsers
RUN playwright install chromium
RUN playwright install-deps chromium
