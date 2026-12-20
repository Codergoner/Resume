/* Chetan Reddy portfolio
   Plain JavaScript, no framework or build step.
   Project details use verified repository URLs. */
(() => {
  'use strict';
  const root = document.documentElement;
  root.classList.add('js');
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

  // 1. Theme preference: dark is the default; the visitor can choose light.
  const themeButton = document.getElementById('theme-toggle');
  function applyTheme(theme) {
    const next = theme === 'light' ? 'light' : 'dark';
    root.dataset.theme = next;
    themeButton.setAttribute('aria-label', `Switch to ${next === 'dark' ? 'light' : 'dark'} theme`);
    document.querySelector('meta[name="theme-color"]').content = next === 'dark' ? '#0b1525' : '#ffffff';
  }
  try { applyTheme(localStorage.getItem('chetan-portfolio-theme')); } catch (_) { applyTheme('dark'); }
  themeButton.addEventListener('click', () => {
    applyTheme(root.dataset.theme === 'dark' ? 'light' : 'dark');
    try { localStorage.setItem('chetan-portfolio-theme', root.dataset.theme); } catch (_) { /* Private browsing may block storage. */ }
  });

  // 2. Mobile menu: Escape, an outside click, or a navigation link closes it.
  const menuButton = document.getElementById('menu-toggle');
  const navigation = document.getElementById('main-navigation');
  const header = document.querySelector('.site-header');
  const mobileLayout = window.matchMedia('(max-width: 960px)');
  function setMenu(open, restoreFocus = false) {
    navigation.classList.toggle('is-open', open);
    menuButton.setAttribute('aria-expanded', String(open));
    menuButton.setAttribute('aria-label', open ? 'Close navigation menu' : 'Open navigation menu');
    if (restoreFocus) menuButton.focus();
  }
  menuButton.addEventListener('click', () => setMenu(menuButton.getAttribute('aria-expanded') !== 'true'));
  navigation.addEventListener('click', event => { if (event.target.closest('a')) setMenu(false); });
  document.addEventListener('click', event => { if (!header.contains(event.target)) setMenu(false); });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && menuButton.getAttribute('aria-expanded') === 'true') setMenu(false, true);
  });
  mobileLayout.addEventListener('change', () => setMenu(false));

  // 3. Scroll reveals. Content stays visible when JavaScript or observers are unavailable.
  const revealElements = document.querySelectorAll('.reveal');
  if ('IntersectionObserver' in window && !reducedMotion.matches) {
    root.classList.add('js-reveal');
    const revealObserver = new IntersectionObserver(entries => {
      entries.forEach(entry => {
        if (entry.isIntersecting) { entry.target.classList.add('is-visible'); revealObserver.unobserve(entry.target); }
      });
    }, { threshold: 0.08 });
    revealElements.forEach(element => revealObserver.observe(element));
  } else revealElements.forEach(element => element.classList.add('is-visible'));

  // 4. Active navigation and back-to-top visibility are updated once per animation frame.
  const navLinks = [...navigation.querySelectorAll('a')];
  const navSections = navLinks.map(link => document.querySelector(link.getAttribute('href')));
  const backToTop = document.getElementById('back-to-top');
  let scrollQueued = false;
  function updateNavigation() {
    const offset = header.offsetHeight + 100;
    let active = -1;
    navSections.forEach((section, index) => { if (section.getBoundingClientRect().top <= offset) active = index; });
    if (window.scrollY + window.innerHeight >= root.scrollHeight - 12) active = navLinks.length - 1;
    navLinks.forEach((link, index) => {
      if (index === active) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    });
    backToTop.hidden = window.scrollY < 650;
    scrollQueued = false;
  }
  window.addEventListener('scroll', () => {
    if (!scrollQueued) { scrollQueued = true; requestAnimationFrame(updateNavigation); }
  }, { passive: true });
  window.addEventListener('resize', updateNavigation);
  updateNavigation();

  // 5. Filter the project grid and show the matching project count.
  const filters = [...document.querySelectorAll('[data-filter]')];
  const cards = [...document.querySelectorAll('[data-project-card]')];
  const filterStatus = document.getElementById('filter-status');
  const emptyState = document.getElementById('project-empty');
  const linkNote = document.getElementById('project-links-note');
  filters.forEach(button => button.addEventListener('click', () => {
    const filter = button.dataset.filter;
    filters.forEach(item => {
      const selected = item === button;
      item.setAttribute('aria-pressed', String(selected));
      item.classList.toggle('active', selected);
    });
    let count = 0;
    let hasUnavailableLinks = false;
    cards.forEach(card => {
      const show = filter === 'all' || card.dataset.categories.split(' ').includes(filter);
      card.hidden = !show;
      if (show) {
        card.classList.add('is-visible');
        count += 1;
        hasUnavailableLinks ||= Boolean(card.querySelector('[data-repo-unavailable]'));
      }
    });
    emptyState.hidden = count !== 0;
    linkNote.hidden = !hasUnavailableLinks;
    filterStatus.textContent = `${count} ${count === 1 ? 'project' : 'projects'}${filter === 'all' ? '' : ` · ${button.textContent}`}`;
    requestAnimationFrame(updateNavigation);
  }));

  // 6. Project information. Keep planned architecture separate from completed work.
  const PROJECTS = {
    yesterday: {
      title: 'The Other Side of Yesterday',
      category: 'Virtual reality · Gaming',
      role: 'Meta VR Start Developer Competition 2026 entry',
      problem: 'Make a seated story playable with hand tracking, including for players who use one hand.',
      solution: 'Built a two-chapter story around the Chronowatch. Players turn its wrist-mounted dial to visit a town in two eras, then return to see the outcome of their choice.',
      features: [
        'Controller-free point-and-pinch controls with a one-handed mode',
        'Gaze selection and a large-text option',
        'Two versions of the same town built through a Blender pipeline'
      ],
      stack: 'Unreal Engine 5.8, C++, OpenXR hand tracking, and Blender. Packaged as an Android APK for Meta Quest 3 and 3S.',
      learning: 'Used automated tests with simulated hands to cover all four story routes. Checked menu and pause interactions in Meta XR Simulator. Physical headset testing is pending.',
      codeUrl: 'https://github.com/Codergoner/the-other-side-of-yesterday',
      demoUrl: 'https://github.com/Codergoner/the-other-side-of-yesterday/releases/tag/v0.3.0-competition-code15',
      demoLabel: 'Quest Release'
    },
    tradegrid: {
      title: 'TradeGrid — Export Documentation MVP',
      category: 'Prototype venture',
      role: 'Product Lead & Technical Builder',
      problem: 'Malaysian SMEs exporting into ASEAN face repetitive form-filling, document rework, and uncertainty about country-specific export documentation.',
      solution: 'Built a full-stack prototype with shipment management, traceable export rules, editable evidence status and server-generated invoice and packing list PDFs.',
      features: ['Shipment creation, editing and deletion with validation', 'Source-linked deterministic export checklist and evidence statuses', 'Commercial invoice and packing list previews and PDF downloads', 'Server-side business validation and atomic JSON storage', 'Mock documentation assistant'],
      stack: 'React and Vite frontend, Node.js and Express API, deterministic shared Malaysian export rules, and JSON-file persistence.',
      learning: 'Implementing workflow modules, traceable requirements, server validation and document generation in a full-stack prototype.',
      codeUrl: 'https://github.com/Codergoner/tradegrid-mvp',
      demoUrl: null
    },
    grocery: {
      title: 'Grocery Website',
      category: 'Academic project · Sunway University',
      role: 'October–December 2024 · Team project',
      problem: 'A grocery storefront needs clear product organization and a straightforward path from browsing to the shopping cart.',
      solution: 'Built a responsive e-commerce front end with category layouts, navigation, and shopping-cart interactions. Collaborated with a three-member team on backend database integration.',
      features: ['Product category layout across 20+ categories', 'Responsive interfaces for different screen sizes', 'Product browsing and clear navigation', 'Shopping-cart interaction flow', 'Front-end pages connected to database functionality through teamwork'],
      stack: 'HTML, CSS, and JavaScript. Backend database integration was part of the team project; the backend technology is not specified in the resume. A separate portfolio browser demo provides a six-product catalog, filters, shopping-basket logic and simulated checkout.',
      learning: 'Responsive layout design, DOM interactions, organizing an e-commerce interface, and coordinating front-end integration with a team.',
      codeUrl: 'https://github.com/Codergoner/Resume/tree/main/demos/grocery',
      codeLabel: 'View Demo Code',
      demoUrl: 'https://chetanreddy.dev/demos/grocery/'
    },
    pokemon: {
      title: 'Pokémon Ga-Ole Mini Game',
      category: 'Academic project · Sunway University',
      role: 'April–August 2024 · Java and database project',
      problem: 'Game mechanics need a structured way to store and retrieve Pokémon attributes, power levels, and evolution information.',
      solution: 'Developed a Java mini game with MySQL database integration, connecting object-oriented game logic to query-based mechanics.',
      features: ['Pokémon attributes, power-level, and evolution data storage', 'MySQL database integration', 'Object-oriented game logic', 'Queries that support game mechanics', 'Schema and query optimization'],
      stack: 'Java, MySQL, and SQL. A separate browser demo uses original elemental characters and JavaScript to demonstrate turn-based combat with structured data.',
      learning: 'Object-oriented design, relational schemas, connecting application logic to a database, and writing queries that support game behavior.',
      codeUrl: 'https://github.com/Codergoner/Resume/tree/main/demos/elemental-arena',
      codeLabel: 'View Demo Code',
      demoUrl: 'https://chetanreddy.dev/demos/elemental-arena/'
    },
    "agent-desk": {
      "title": "TradeGrid Agent Desk",
      "category": "Hackathon Project",
      "role": "Open Agentic Web Challenge entry",
      "problem": "Exporters need to identify which requirements apply to one shipment and make informed decisions about missing evidence.",
      "solution": "Built a browser-based desk with a shipment form, rules-based checklist, and an agent network that works against the same shipment state.",
      "features": [
        "Ten deterministic Malaysian export rules with official source references",
        "Coordinator, requirements specialist and trade terms specialist agents",
        "Five structured actions for reading and updating shipment information",
        "GitHub Pages deployment with a bring-your-own-provider-key runtime"
      ],
      "stack": "JavaScript, HTML, CSS, HOCON agent definitions, shared TradeGrid rule engine, and the Cognizant Agentic Web browser runtime.",
      "learning": "Designing agent actions around a shared application state and deterministic rules. The first build is deployed; live AI-model testing is still pending.",
      "codeUrl": "https://github.com/Codergoner/tradegrid-agent-desk",
      "demoUrl": "https://codergoner.github.io/tradegrid-agent-desk/"
    },
    "robot-navigation": {
      "title": "Wall-Following Robot Navigation",
      "category": "Academic Project",
      "role": "Sunway University team project · 2026",
      "problem": "A robot needs to follow walls while avoiding collisions using sensor readings.",
      "solution": "Co-trained a Python neural network on 5,456 samples from 24 ultrasonic sensors and evaluated the policy in simulation.",
      "features": [
        "Sensor-based training data",
        "Chronological test split with 94.2% accuracy",
        "Closed-loop navigation in NVIDIA Isaac Sim",
        "Zero logged collisions in two five-minute simulation runs"
      ],
      "stack": "Python, NumPy, neural network inference, and NVIDIA Isaac Sim.",
      "learning": "Evaluating model performance on sequential data and testing closed-loop navigation under simulated conditions.",
      "codeUrl": "https://github.com/Codergoner/Resume/tree/main/projects/wall-following-robot",
      "demoUrl": null
    },
    "solarclean": {
      "title": "SolarClean",
      "category": "Academic Project",
      "role": "Sunway University team project · 2026",
      "problem": "Solar-panel cleaning must balance cleaning effectiveness with battery and temperature constraints.",
      "solution": "Co-developed a 27-rule Mamdani fuzzy controller to adjust brush intensity and robot speed in response to dust, charge and temperature.",
      "features": [
        "Fuzzy input variables for dust, battery charge and temperature",
        "Brush intensity and travel-speed outputs",
        "27-rule Mamdani inference controller",
        "Synthetic low-battery and high-temperature shutdown tests"
      ],
      "stack": "Python and Mamdani fuzzy inference.",
      "learning": "Designing control rules for uncertain inputs and testing safety-related shutdown behaviour.",
      "codeUrl": "https://github.com/Codergoner/solarclean-isaac-sim",
      "codeLabel": "View Code",
      "demoUrl": null
    },
    "studentsphere": {
      "title": "StudentSphere",
      "category": "Web Application",
      "role": "Student marketplace prototype",
      "problem": "Students need a convenient way to discover items, services and opportunities within their community.",
      "solution": "Developed a web application prototype with marketplace listings, user-facing pages and a Socket.IO chat server.",
      "features": [
        "Item and service listings with search and condition filters",
        "Real-time chat using Socket.IO",
        "Login, signup and profile pages",
        "Careers and leaderboard pages"
      ],
      "stack": "HTML, CSS, JavaScript, Node.js, Express and Socket.IO.",
      "learning": "Building connected web experiences and integrating real-time messaging with a static frontend.",
      "codeUrl": "https://github.com/Codergoner/StudentSphere",
      "demoUrl": null
    },
    "community": {
      "title": "Community Engagement Platform",
      "category": "Desktop Prototype",
      "role": "Object-oriented programming project",
      "problem": "Agricultural communities need ways to coordinate activities and share knowledge and resources.",
      "solution": "Implemented a minimal desktop community-platform prototype using object-oriented domain models and JavaFX interfaces.",
      "features": [
        "Farmer, volunteer and community-leader roles",
        "Event and resource management",
        "Forum interactions and notifications",
        "Login, signup and dashboard interfaces"
      ],
      "stack": "Scala 2.13, JavaFX, FXML, sbt and SQLite JDBC dependency.",
      "learning": "Applying object-oriented design to role-based workflows and separating domain models from UI controllers.",
      "codeUrl": "https://github.com/Codergoner/OOP-",
      "demoUrl": null
    },
    "food-dashboard": {
      "title": "Food & Nutrition Dashboard",
      "category": "Desktop Application",
      "role": "Scala desktop development project",
      "problem": "Users need an organized way to search food items and view nutrition information.",
      "solution": "Created a desktop application structure with food and user repositories, nutrition filters and role-specific dashboards.",
      "features": [
        "Food search by name, category and meal type",
        "Calorie, protein, fat and carbohydrate filters",
        "Date selector and food cards",
        "User and admin dashboards with data repository classes"
      ],
      "stack": "Scala 3, ScalaFX, FXML, ScalikeJDBC and H2.",
      "learning": "Connecting desktop interfaces to repository layers, modeling nutrition data and creating useful filters.",
      "codeUrl": "https://github.com/Codergoner/friends-op",
      "demoUrl": null
    },
    "resume-portfolio": {
      "title": "Interactive Résumé Portfolio",
      "category": "Live Website",
      "role": "Personal portfolio website",
      "problem": "Recruiters need quick access to my projects, skills, education, credentials and résumé.",
      "solution": "Published a responsive static portfolio on GitHub Pages with project details, navigation, dark and light themes and downloadable résumé.",
      "features": [
        "Responsive layouts for mobile and desktop",
        "Category filters and project detail dialogs",
        "Theme toggle and accessible navigation",
        "Custom domain and HTTPS",
        "Downloadable résumé"
      ],
      "stack": "HTML, CSS, vanilla JavaScript, and GitHub Pages.",
      "learning": "Creating a recruiter-focused portfolio and publishing a static site on a custom domain.",
      "codeUrl": "https://github.com/Codergoner/Resume",
      "demoUrl": "https://chetanreddy.dev/",
      "demoLabel": "Visit website"
    }
  };

  // Only render external links that have verified HTTP(S) destinations.
  function projectLink(label, url) {
    if (!url) return null;
    let parsed;
    try { parsed = new URL(url); } catch (_) { return null; }
    if (parsed.protocol !== 'https:' && parsed.protocol !== 'http:') return null;
    const element = document.createElement('a');
    element.textContent = label;
    element.href = parsed.href;
    element.target = '_blank';
    element.rel = 'noopener noreferrer';
    return element;
  }

  // 7. Native dialog: focus stays within the open dialog; Escape closes it.
  const dialog = document.getElementById('project-dialog');
  const dialogTitle = document.getElementById('dialog-title');
  const dialogContent = document.getElementById('dialog-content');
  const dialogLinks = document.getElementById('dialog-links');
  const closeDialog = document.getElementById('dialog-close');
  let previousFocus;
  function addDialogSection(title, content) {
    const section = document.createElement('section');
    section.className = 'dialog-section';
    const heading = document.createElement('h3');
    heading.textContent = title;
    section.append(heading);
    if (Array.isArray(content)) {
      const list = document.createElement('ul');
      content.forEach(text => { const item = document.createElement('li'); item.textContent = text; list.append(item); });
      section.append(list);
    } else { const paragraph = document.createElement('p'); paragraph.textContent = content; section.append(paragraph); }
    dialogContent.append(section);
  }
  document.querySelectorAll('.detail-trigger').forEach(button => button.addEventListener('click', () => {
    const project = PROJECTS[button.dataset.project];
    previousFocus = button;
    dialogTitle.textContent = project.title;
    document.getElementById('dialog-category').textContent = project.category;
    document.getElementById('dialog-role').textContent = project.role;
    dialogContent.replaceChildren();
    addDialogSection('The problem', project.problem);
    addDialogSection('The solution', project.solution);
    addDialogSection('Key features', project.features);
    addDialogSection('Tech stack & implementation', project.stack);
    addDialogSection('What I learned', project.learning);
    const links = [projectLink(project.codeLabel || 'View Code', project.codeUrl), projectLink(project.demoLabel || 'View Demo', project.demoUrl)].filter(Boolean);
    links.forEach(link => { link.className = 'button secondary'; });
    dialogLinks.replaceChildren(...links);
    dialogLinks.hidden = links.length === 0;
    document.getElementById('dialog-links-note').hidden = links.length !== 0;
    dialog.showModal();
    dialog.scrollTop = 0;
    document.body.classList.add('modal-open');
    closeDialog.focus();
  }));
  closeDialog.addEventListener('click', () => dialog.close());
  dialog.addEventListener('click', event => {
    if (event.target !== dialog) return;
    const bounds = dialog.getBoundingClientRect();
    if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) dialog.close();
  });
  dialog.addEventListener('close', () => {
    document.body.classList.remove('modal-open');
    if (previousFocus?.isConnected) previousFocus.focus();
  });

  // 8. Real resume download, with brief visual feedback (no analytics or tracking).
  document.querySelectorAll('.resume-download').forEach(link => {
    const label = link.querySelector('.button-label');
    const originalLabel = label.textContent;
    let feedbackTimer;
    link.addEventListener('click', () => {
      clearTimeout(feedbackTimer);
      label.textContent = 'Downloading…';
      feedbackTimer = setTimeout(() => { label.textContent = originalLabel; }, 1600);
    });
  });

  // 9. Clipboard feedback. The email remains selectable if clipboard access is blocked.
  const copyButton = document.getElementById('copy-email');
  const copyStatus = document.getElementById('copy-status');
  let copyTimer;
  copyButton.addEventListener('click', async () => {
    clearTimeout(copyTimer);
    try { await navigator.clipboard.writeText('reddychetan179@gmail.com'); copyStatus.textContent = 'Email copied'; }
    catch (_) { copyStatus.textContent = 'Select the email above to copy it.'; }
    copyTimer = setTimeout(() => { copyStatus.textContent = ''; }, 4500);
  });
})();
