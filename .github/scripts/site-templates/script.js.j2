function enableImagePairs(document) {
    const imagePairs = document.querySelectorAll('.image-pair');

    imagePairs.forEach(pair => {
        const images = pair.querySelectorAll('.image-comparison');
        const titles = pair.querySelectorAll('.image-title');
        let activeState = 'source';

        function applyActiveState(newState) {
            images.forEach(img => {
                img.style.display = (img.dataset.state === newState) ? 'block' : 'none';
            });

            titles.forEach(title => {
                title.style.fontWeight = (title.dataset.state === newState) ? 'bold' : 'normal';
            });

            if (newState === 'golden') {
                pair.classList.add("image-pair-golden");
            } else {
                pair.classList.remove("image-pair-golden");
            }

            activeState = newState;
        }

        function swapImagesAndTitles() {
            const newState = activeState === 'source' ? 'golden' : 'source';
            applyActiveState(newState);
        }

        applyActiveState(activeState);
        images.forEach(img => {
            img.addEventListener('click', swapImagesAndTitles);
        });
    });
}

function enableViewLinks(document) {
    const viewLinks = document.querySelectorAll('.view-link');

    viewLinks.forEach(link => {

        const container = link.closest('.titled-image-container');
        if (container) {
            const hiddenImage = container.querySelector('.hidden-image');
            if (hiddenImage) {

                link.addEventListener('click', (event) => {
                    event.preventDefault();
                    hiddenImage.style.display = 'block';
                    link.style.display = 'none';
                });

                hiddenImage.addEventListener('click', () => {
                    hiddenImage.style.display = 'none';
                    link.style.display = 'block';
                });
            }
        }
    });
}

function enableAnchorLinks(document) {
    function addClickHandler(element) {
        if (element.id) {
            element.addEventListener('click', () => {
                window.location.hash = element.id;
            });
        }
    }

    const h2Elements = document.querySelectorAll('h2');
    h2Elements.forEach(addClickHandler);
    const h3Elements = document.querySelectorAll('h3');
    h3Elements.forEach(addClickHandler);
}

function enableReleaseFilter(document) {
    const form = document.getElementById('release-filter');
    if (!form) {
        return;
    }

    const storageKey = 'release-filter';
    const sections = document.querySelectorAll('.version-section');
    const radios = form.querySelectorAll('input[name="release-filter"]');

    function isVisible(section, mode) {
        if (section.dataset.prerelease !== 'true') {
            return true;
        }
        if (mode === 'none') {
            return false;
        }
        if (mode === 'latest') {
            return section.dataset.latestPrerelease === 'true';
        }
        return true;
    }

    function applyFilter(mode) {
        sections.forEach(section => {
            section.classList.toggle('filtered-out', !isVisible(section, mode));
        });
        radios.forEach(radio => {
            radio.checked = radio.value === mode;
        });
    }

    let mode = 'latest';
    try {
        mode = window.localStorage.getItem(storageKey) || mode;
    } catch (e) {
        // localStorage may be unavailable (e.g., file:// URLs or privacy settings).
    }

    // Never hide a section that the user explicitly navigated to.
    if (window.location.hash) {
        const target = document.getElementById(decodeURIComponent(window.location.hash.substring(1)));
        const targetSection = target ? target.closest('.version-section') : null;
        if (targetSection && !isVisible(targetSection, mode)) {
            mode = 'all';
        }
    }

    applyFilter(mode);
    form.hidden = false;

    radios.forEach(radio => {
        radio.addEventListener('change', () => {
            if (!radio.checked) {
                return;
            }
            applyFilter(radio.value);
            try {
                window.localStorage.setItem(storageKey, radio.value);
            } catch (e) {
                // Ignore persistence failures.
            }
        });
    });
}

document.addEventListener('DOMContentLoaded', () => {
    enableReleaseFilter(document);
    enableViewLinks(document);
    enableImagePairs(document);
    enableAnchorLinks(document);
});