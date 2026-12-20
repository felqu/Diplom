<script setup lang="ts">
import { ref } from 'vue'
import Brand from '../components/Brand.vue'
import Icon from '../components/Icon.vue'
import { page, current, go, href } from '../routes'
const email = ref('')
const password = ref('')
const confirmation = ref('')
const visible = ref(false)
const repeatVisible = ref(false)
const remember = ref(false)
function submit() {
  if (page.value === '3') {
    go(
      password.value.length >= 8 && password.value === confirmation.value
        ? 'passwordChanged'
        : 'invalid',
    )
  } else if (page.value === '2') go('sent')
  else {
    if (remember.value) sessionStorage.setItem('mera.email', email.value)
    else sessionStorage.removeItem('mera.email')
    const login = email.value.trim().toLowerCase().split('@')[0]
    go(
      ['admin', 'i.petrov'].includes(login)
        ? '8'
        : ['employee', 'o.smirnov'].includes(login)
          ? '46'
          : '16',
    )
  }
}
email.value = sessionStorage.getItem('mera.email') ?? ''
remember.value = Boolean(email.value)
</script>
<template>
  <main v-if="['6', '7'].includes(page)" class="error">
    <Brand /><strong>{{ page === '6' ? '403' : '404' }}</strong>
    <h1>{{ current.title }}</h1>
    <p>
      {{
        page === '6'
          ? 'У вас нет прав на просмотр этой страницы'
          : 'Проверьте адрес страницы или откройте главную'
      }}
    </p>
    <div>
      <a class="btn primary" :href="href('16')">На главную</a
      ><button class="btn" @click="go('help')">Помощь</button>
    </div>
  </main>
  <main v-else class="access">
    <form :class="{ recover: page === '2' }" @submit.prevent="submit">
      <Brand />
      <h1>{{ current.title }}</h1>
      <p>
        {{
          page === '2'
            ? 'Отправим ссылку на вашу рабочую почту'
            : page === '3'
              ? 'Используйте не менее 8 символов'
              : ''
        }}
      </p>
      <label v-if="page !== '3'"
        >Рабочая почта
        <input
          type="email"
          v-model="email"
          autocomplete="username"
          placeholder="a.korneeva@example.ru"
        />
      </label>
      <label v-if="page !== '2'"
        >{{ page === '1' ? 'Пароль' : 'Новый пароль' }}
        <input
          :type="visible ? 'text' : 'password'"
          v-model="password"
          :autocomplete="page === '1' ? 'current-password' : 'new-password'"
          placeholder="••••••••••••"
        />
        <button
          type="button"
          :aria-label="visible ? 'Скрыть пароль' : 'Показать пароль'"
          @click="visible = !visible"
        >
          <Icon :name="visible ? 'Eye' : 'EyeOff'" />
        </button>
      </label>
      <label v-if="page === '3'"
        >Повторите пароль
        <input
          :type="repeatVisible ? 'text' : 'password'"
          v-model="confirmation"
          autocomplete="new-password"
          placeholder="••••••••••••"
        />
        <button
          type="button"
          aria-label="Показать или скрыть повтор пароля"
          @click="repeatVisible = !repeatVisible"
        >
          <Icon :name="repeatVisible ? 'Eye' : 'EyeOff'" />
        </button>
      </label>
      <div v-if="page === '1'" class="options">
        <label
          ><input type="checkbox" v-model="remember" />Запомнить меня</label
        >
        <a :href="href('2')">Забыли пароль?</a>
      </div>
      <button class="btn primary">
        {{
          page === '1'
            ? 'Войти'
            : page === '2'
              ? 'Отправить ссылку'
              : 'Сохранить пароль'
        }}
      </button>
      <a v-if="page !== '1'" :href="href('1')">Вернуться ко входу</a>
      <button type="button" class="help" @click="go('help')">
        Помощь со входом
      </button>
    </form>
  </main>
</template>
<style scoped>
.access {
  min-height: 100dvh;
  background: white;
  padding: clamp(36px, 17vh, 164px) 20px 40px;
}
form {
  max-width: 424px;
  margin: auto;
  display: flex;
  flex-direction: column;
  font-weight: 500;
}
.recover {
  padding-top: 60px;
}
h1 {
  margin: 50px 0 14px;
}
form p {
  font-size: 16px;
  font-weight: 400;
  color: var(--muted);
  min-height: 68px;
}
form > label {
  display: grid;
  gap: 10px;
  font-size: 14px;
  position: relative;
}
form > label + label {
  margin-top: 28px;
}
form > label button {
  position: absolute;
  bottom: 0;
  right: 0;
  height: 48px;
  width: 48px;
  display: grid;
  place-content: center;
  color: var(--muted);
}
form > label input {
  width: 100%;
  height: 48px;
  padding: 0 48px 0 16px;
  border-radius: 8px;
  border: 1px solid var(--edge);
  font-size: 15px;
  font-weight: 400;
}
.options,
.options label {
  display: flex;
  gap: 12px;
  align-items: center;
}
.options {
  justify-content: space-between;
  margin: 24px 0 8px;
  flex-wrap: wrap;
}
.options label {
  font-weight: 400;
}
form > .btn,
form > a,
.help {
  margin-top: 32px;
  text-align: center;
}
form > .btn {
  height: 48px;
}
.help {
  color: var(--muted);
}
form > a + .help {
  margin-top: 24px;
}
.error {
  min-height: 100vh;
  text-align: center;
  padding: 38px 54px;
}
.error .brand {
  display: flex;
}
.error strong {
  display: block;
  font-size: 100px;
  letter-spacing: -0.025em;
  margin-top: 132px;
  font-weight: 600;
}
.error h1 {
  margin: 76px 0 30px;
  font-weight: 600;
}
.error p {
  font-size: 18px;
  color: var(--muted);
}
.error div {
  display: flex;
  gap: 24px;
  justify-content: center;
  margin-top: 56px;
}
.error .btn {
  width: 208px;
}
@media (max-width: 520px) {
  h1 {
    font-size: 27px;
  }
  .error {
    padding: 30px 16px;
  }
  .recover {
    padding-top: 0;
  }
}
</style>
