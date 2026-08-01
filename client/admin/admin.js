document.addEventListener('DOMContentLoaded', () => {
  const form = document.getElementById('inviteForm');
  form?.addEventListener('submit', async (e) => {
    e.preventDefault();
    console.log('Generating link...');
  });
});
