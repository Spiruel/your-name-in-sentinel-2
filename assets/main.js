const header = document.getElementById('header');
const nameInput = document.getElementById('nameInput');
const enterButton = document.getElementById('enterButton');
const nameBoxes = document.getElementById('nameBoxes');
const downloadButton = document.getElementById('downloadBtn');
const qrCodeButton = document.getElementById('qrCodeBtn');
const qrCloseButton = document.getElementById('qr-close-btn');
const qrPopup = document.getElementById('qr-popup');
const qrContainerPopup = document.getElementById('QRContainerPopup');
const helpCloseButton = document.getElementById('help-close-btn');
const floatingWrapper = document.getElementById('floating-wrapper');
const locationTitle = document.getElementById('locationTitle');
const locationCoords = document.getElementById('locationCoordinates');
const textBelowTitle = document.getElementById('textBelowTitle');
const helpContainer = document.getElementById('helpContainer');
const helpIcon = document.getElementById('helpIcon');
const copyLinkButton = document.getElementById('copy-link-btn');
const info1 = document.getElementById('info1');
const info2 = document.getElementById('info2');
const info3 = document.getElementById('info3');
const inspirationCredit = document.getElementById('inspirationCredit');

const baseUrl = window.location.origin + window.location.pathname;
let currentCustomLink = [];
let currentImageUrl = '';
let imageSelected = false;
let kioskMode = false;
let embedMode = false;
let hyperwallMode = false;
let cycleMode = false;
let inactivityTimer;
let cycleTimer;
let typingInterval;
const inactivityTime = 240_000;
const timeInBetweenCycles = 10_000;
let previousWordTime = 0;
const imageAnimationWaitTime = 150;

let pools = {};

const cycleWords = [
  'sentinel2',
  'copernicus',
  'earth',
  'orbit',
  'europe',
  'glacier',
  'delta',
  'ocean',
  'forest',
  'atlas',
];

const badWords = [
  'asshole', 'arsehole', 'arse', 'ass', 'bitch', 'bastard', 'bollocks',
  'bullshit', 'cock', 'cunt', 'dickhead', 'fuck', 'fucker', 'fucking',
  'fag', 'faggot', 'goddamn', 'joder', 'kike', 'motherfucker', 'nigga',
  'nigger', 'pussy', 'penis', 'puta', 'pendejo', 'piss', 'slut', 'shit',
  'shite', 'twat', 'whore',
];

const badWordReplies = [
  'Please no profanity!',
  'Only nice language, thank you',
  'No bad words!',
  'Come on, really?',
];

function containsBadWords(text) {
  const lower = text.toLowerCase();
  return badWords.some((w) => new RegExp(`\\b${w}\\b`, 'i').test(lower));
}

function resetPools() {
  pools = {};
  for (const [letter, imgs] of Object.entries(LETTERS_CONFIG)) {
    pools[letter] = imgs.map((_, i) => i);
  }
}

function pickImage(letter) {
  const l = letter.toLowerCase();
  const cfg = LETTERS_CONFIG[l];
  if (!cfg || cfg.length === 0) return null;
  const pool = pools[l];
  if (pool && pool.length > 0) {
    const idx = Math.floor(Math.random() * pool.length);
    const pick = pool[idx];
    pool.splice(idx, 1);
    return cfg[pick];
  }
  return cfg[Math.floor(Math.random() * cfg.length)];
}

function findConfigById(id) {
  for (const imgs of Object.values(LETTERS_CONFIG)) {
    const found = imgs.find((c) => c.id === id);
    if (found) return found;
  }
  return null;
}

function convertRange(val, r1, r2) {
  return ((val - r1[0]) * (r2[1] - r2[0])) / (r1[1] - r1[0]) + r2[0];
}

function showInfo(cfg) {
  locationTitle.classList.add('active');
  locationCoords.classList.add('active');
  locationTitle.textContent = cfg.title;
  locationTitle.href = copernicusUrl(cfg);
  locationCoords.textContent = cfg.coords;
  locationCoords.href = cfg.maps;
}

function hideInfo() {
  locationTitle.classList.remove('active');
  locationCoords.classList.remove('active');
  imageSelected = false;
}

function buildCompositeDataUrl() {
  const children = Array.from(nameBoxes.children);
  if (children.length === 0) return null;

  const tileH = 720;
  const tileW = 300;
  const letterGap = 24;
  const spaceWidth = 96;

  const loadedItems = children.map((el) => {
    if (el.classList.contains('blankDiv')) {
      return { type: 'space', w: spaceWidth };
    }
    if (el.tagName === 'IMG' && el.complete && el.naturalWidth > 0) {
      const w = Math.round((el.naturalWidth / el.naturalHeight) * tileH);
      return { type: 'img', el, w };
    }
    return { type: 'img', el: null, w: tileW };
  });

  let totalW = 0;
  loadedItems.forEach((item, i) => {
    totalW += item.w;
    if (i < loadedItems.length - 1 && item.type !== 'space' && loadedItems[i + 1].type !== 'space') {
      totalW += letterGap;
    }
  });

  if (totalW <= 0) return null;

  const canvas = document.createElement('canvas');
  canvas.width = totalW;
  canvas.height = tileH;
  const ctx = canvas.getContext('2d');

  let x = 0;
  loadedItems.forEach((item, i) => {
    if (item.type === 'img' && item.el) {
      ctx.drawImage(item.el, x, 0, item.w, tileH);
    }
    x += item.w;
    if (i < loadedItems.length - 1 && item.type !== 'space' && loadedItems[i + 1].type !== 'space') {
      x += letterGap;
    }
  });

  return canvas.toDataURL('image/png');
}

function updateShareUrl() {
  const params = new URLSearchParams();
  currentCustomLink.forEach((id, i) => {
    params.set(`img${i + 1}`, id);
  });
  currentImageUrl = currentCustomLink.length > 0 ? `${baseUrl}?${params}` : baseUrl;
}

function generateQR(url) {
  const qrSize = hyperwallMode ? 170 : 250;
  const opts = { width: qrSize, margin: 1 };
  if (hyperwallMode) {
    opts.color = { dark: '#ffffff', light: '#000000' };
  }

  QRCode.toDataURL(url, opts)
    .then((qrDataUrl) => {
      const qrImg = document.getElementById('qr-img');
      qrImg.src = qrDataUrl;

      if (hyperwallMode) {
        if (!document.getElementById('hyperwall-qr-label')) {
          const label = document.createElement('div');
          label.id = 'hyperwall-qr-label';
          label.textContent = 'Share your image!';
          label.style.color = '#ffffff';
          label.style.fontSize = '14px';
          label.style.fontWeight = 'bold';
          label.style.marginBottom = '10px';
          label.style.fontFamily = '"Inter", sans-serif';
          qrContainerPopup.insertBefore(label, qrImg);
        }
        qrImg.classList.add('hide');
        setTimeout(() => qrImg.classList.remove('hide'), 800);
      } else {
        const compositeUrl = buildCompositeDataUrl();
        if (compositeUrl) {
          document.getElementById('final-img').src = compositeUrl;
        }
      }
    })
    .catch((err) => console.error('QR generation failed:', err));
}

function downloadImage() {
  const dataUrl = buildCompositeDataUrl();
  if (!dataUrl) return;
  const rawName = nameInput.value.trim().replace(/\s+/g, '-') || 'sentinel-2-name';
  const link = document.createElement('a');
  link.href = dataUrl;
  link.download = `${rawName}.png`;
  link.click();
}

function createImages(input, customLetterArray) {
  resetPools();
  currentCustomLink = [];

  const chars = input.replace(/[^a-zA-Z0-9 ]/g, '').slice(0, 50);

  setTimeout(() => {
    while (nameBoxes.firstChild) {
      nameBoxes.removeChild(nameBoxes.firstChild);
    }

    const gap = convertRange(chars.length, [1, 50], [1, 0.1]);
    nameBoxes.style.gap = `${gap}%`;

    for (let i = 0; i < chars.length; i++) {
      const ch = chars[i];
      if (ch === ' ') {
        const blank = document.createElement('div');
        blank.classList.add('blankDiv');
        blank.style.width = `${convertRange(chars.length, [1, 50], [2, 5])}%`;
        nameBoxes.appendChild(blank);
        currentCustomLink.push('space');
        continue;
      }

      let cfg = null;
      if (customLetterArray && customLetterArray[i] && customLetterArray[i] !== 'space') {
        cfg = findConfigById(customLetterArray[i]);
      }
      if (!cfg) cfg = pickImage(ch);
      if (!cfg) continue;

      currentCustomLink.push(cfg.id);

      const img = document.createElement('img');
      img.setAttribute('draggable', 'false');
      img.src = `./images/${cfg.id}.jpg?v=13`;
      img.alt = cfg.id;
      if (kioskMode) img.classList.add('kiosk');

      img.addEventListener('mouseover', () => {
        if (!imageSelected) showInfo(cfg);
      });

      setTimeout(() => {
        setTimeout(() => img.classList.add('active'), imageAnimationWaitTime * i);
      }, imageAnimationWaitTime);

      nameBoxes.appendChild(img);
    }

    updateShareUrl();
    if (hyperwallMode) {
      generateQR(currentImageUrl);
    }

    setTimeout(() => {
      enterButton.classList.remove('disable');
    }, previousWordTime);
  }, previousWordTime);
}

function enterButtonClick() {
  const input = nameInput.value.trim();
  if (!input) return;
  if (enterButton.classList.contains('disable')) return;
  enterButton.classList.add('disable');

  if (textBelowTitle.classList.contains('active') && !cycleMode) {
    textBelowTitle.classList.remove('active');
  }

  if (!/^[A-Za-z0-9 ]+$/.test(input) || containsBadWords(input)) {
    enterButton.classList.remove('disable');
    return;
  }

  if (hyperwallMode) {
    const qrImg = document.getElementById('qr-img');
    if (qrImg) qrImg.classList.add('hide');
  }

  hideInfo();
  previousWordTime = nameBoxes.children.length * imageAnimationWaitTime + 250;
  for (let i = 0; i < nameBoxes.children.length; i++) {
    const child = nameBoxes.children[i];
    setTimeout(() => child.classList.remove('active'), imageAnimationWaitTime * i);
  }
  createImages(input);
  if (header) header.scrollIntoView({ behavior: 'smooth' });
}

function startInactivityTimer() {
  clearTimeout(inactivityTimer);
  clearTimeout(typingInterval);
  clearTimeout(cycleTimer);
  inactivityTimer = setTimeout(() => {
    cycleMode = true;
    if (!textBelowTitle.classList.contains('active')) {
      textBelowTitle.classList.add('active');
    }
    typeRandomWord(cycleWords, nameInput);
  }, inactivityTime);
}

function typeRandomWord(wordsArray, inputEl, speed = 200) {
  const word = wordsArray[Math.floor(Math.random() * wordsArray.length)];
  let idx = 0;
  inputEl.value = '';
  if (!cycleMode) return;
  typingInterval = setInterval(() => {
    if (idx < word.length) {
      inputEl.value += word[idx];
      idx++;
    } else {
      clearInterval(typingInterval);
      typingInterval = null;
      enterButtonClick();
      cycleTimer = setTimeout(() => {
        if (cycleMode) typeRandomWord(wordsArray, inputEl, speed);
      }, timeInBetweenCycles);
    }
  }, speed);
}

function toggleKioskMode() {
  kioskMode = true;
  locationTitle.classList.add('kiosk');
  locationCoords.classList.add('kiosk');
  nameBoxes.classList.add('kiosk');
  floatingWrapper.classList.add('kiosk');
  info1.classList.add('kiosk');
  info2.classList.add('kiosk');
  info3.classList.add('kiosk');
  downloadButton.remove();
  copyLinkButton.remove();
  if (inspirationCredit) inspirationCredit.classList.add('hidden');
  cycleMode = true;
  typeRandomWord(cycleWords, nameInput);

  const kbDiv = document.createElement('div');
  kbDiv.classList.add('simple-keyboard');
  document.body.appendChild(kbDiv);

  new window.SimpleKeyboard.default({
    onKeyPress: handleKbPress,
    layout: {
      default: [
        '1 2 3 4 5 6 7 8 9 0',
        'q w e r t y u i o p {backspace}',
        'a s d f g h j k l',
        'z x c v b n m {enter}',
        '{space}',
      ],
    },
    display: { '{backspace}': '⌫', '{enter}': 'Enter', '{space}': 'Space' },
  });

  kbDiv.addEventListener('mousedown', (e) => e.preventDefault());
  startInactivityTimer();
}

function toggleEmbedMode() {
  embedMode = true;
  locationTitle.classList.add('kiosk');
  locationCoords.classList.add('kiosk');
  floatingWrapper.classList.add('embed');
  copyLinkButton.remove();
  if (inspirationCredit) inspirationCredit.classList.add('hidden');
  nameBoxes.style.top = '30%';
  header.remove();
}

function toggleHyperwallMode() {
  hyperwallMode = true;
  document.body.classList.add('hyperwall');
  locationTitle.classList.add('kiosk');
  locationCoords.classList.add('kiosk');
  floatingWrapper.classList.add('hyperwall');
  nameBoxes.classList.add('hyperwall');
  downloadButton.remove();
  qrCodeButton.remove();
  copyLinkButton.remove();
  enterButton.remove();
  if (inspirationCredit) inspirationCredit.classList.add('hidden');
  nameBoxes.style.top = '30%';
  header.remove();
  qrContainerPopup.classList.add('hyperwall');
  qrPopup.classList.add('hyperwall');

  setTimeout(() => nameInput.focus(), 100);
}

function handleKbPress(btn) {
  nameInput.focus();
  if (btn === '{backspace}') {
    nameInput.value = nameInput.value.slice(0, -1);
    if (cycleMode) {
      nameInput.value = '';
      cycleMode = false;
      clearTimeout(inactivityTimer);
      clearTimeout(typingInterval);
      clearTimeout(cycleTimer);
    }
  } else if (btn === '{enter}') {
    if (!enterButton.classList.contains('disable')) enterButtonClick();
  } else if (btn === '{space}') {
    nameInput.value += ' ';
  } else {
    if (cycleMode) {
      nameInput.value = '';
      cycleMode = false;
      clearTimeout(inactivityTimer);
      clearTimeout(typingInterval);
      clearTimeout(cycleTimer);
    }
    nameInput.value += btn;
  }
  if (kioskMode) startInactivityTimer();
}

function checkSearchParams() {
  const params = new URLSearchParams(window.location.search);
  let input = '';
  const custom = [];

  for (const [key, value] of params) {
    if (key === 'mode') {
      if (value === 'kiosk') toggleKioskMode();
      else if (value === 'embed') toggleEmbedMode();
      else if (value === 'hyperwall') toggleHyperwallMode();
    } else if (key.startsWith('img')) {
      if (value === 'space') {
        input += ' ';
        custom.push('space');
      } else {
        input += value.charAt(0);
        custom.push(value);
      }
    }
  }

  if (input) {
    nameInput.value = input;
    createImages(input, custom);
    return true;
  }
  return false;
}

enterButton.addEventListener('click', enterButtonClick);

document.addEventListener('keypress', (e) => {
  if (e.key === 'Enter') {
    e.preventDefault();
    if (!enterButton.classList.contains('disable')) enterButtonClick();
  }
});

nameInput.addEventListener('input', function () {
  this.value = this.value.replace(/[^a-zA-Z0-9\s]/g, '');
});

window.addEventListener('click', (event) => {
  const target = event.target;
  if (target.matches('#nameBoxes img')) {
    if (target.classList.contains('selected')) {
      imageSelected = false;
    } else {
      Array.from(nameBoxes.children).forEach((el) => el.classList.remove('selected'));
      imageSelected = true;
    }
    target.classList.toggle('selected');
    const cfg = findConfigById(target.alt);
    if (cfg) showInfo(cfg);
    helpContainer.classList.remove('active');
  } else if (target === qrPopup && !hyperwallMode) {
    qrPopup.classList.remove('active');
  } else if (target === helpContainer) {
    helpContainer.classList.remove('active');
  } else {
    Array.from(nameBoxes.children).forEach((el) => el.classList.remove('selected'));
    imageSelected = false;
  }

  if (cycleMode && target !== enterButton) {
    cycleMode = false;
    clearTimeout(inactivityTimer);
    clearTimeout(typingInterval);
    clearTimeout(cycleTimer);
  }
  if (kioskMode) startInactivityTimer();
});

downloadButton.addEventListener('click', (e) => {
  e.preventDefault();
  downloadImage();
});

qrCodeButton.addEventListener('click', (e) => {
  e.preventDefault();
  updateShareUrl();
  generateQR(currentImageUrl || baseUrl);
  qrPopup.classList.add('active');
});

qrCloseButton.addEventListener('click', () => qrPopup.classList.remove('active'));

copyLinkButton.addEventListener('click', () => {
  const url = currentImageUrl || baseUrl;
  const text = document.getElementById('copy-link-text');
  const icon = document.getElementById('copy-link-icon');
  navigator.clipboard.writeText(url).then(() => {
    text.textContent = 'Link Copied';
    icon.className = 'fas fa-check';
    setTimeout(() => {
      text.textContent = 'Copy Link';
      icon.className = 'fas fa-link';
    }, 3000);
  }).catch(() => alert('Failed to copy link'));
});

helpIcon.addEventListener('click', () => helpContainer.classList.toggle('active'));
helpIcon.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') helpContainer.classList.toggle('active');
});
helpCloseButton.addEventListener('click', () => helpContainer.classList.remove('active'));

const faviconFrames = Array.from(
  { length: 9 },
  (_, i) => `./favicon/favicon-${i + 1}.ico?v=13`
);

function startFaviconAnimation() {
  const faviconEl = document.getElementById('favicon');
  if (!faviconEl) return;
  let idx = 0;
  function step() {
    faviconEl.href = faviconFrames[idx];
    const delay = idx === 0 ? 2000 : 1000;
    idx = (idx + 1) % faviconFrames.length;
    setTimeout(step, delay);
  }
  step();
}

const loadedFromParams = checkSearchParams();
if (!loadedFromParams && !kioskMode) {
  createImages('sentinel2');
}
startFaviconAnimation();
