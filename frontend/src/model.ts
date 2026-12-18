export interface Field {
  key: string
  value?: string
  caption?: string
  placeholder?: string
  choices?: string[]
  search?: boolean
  area?: boolean
}
export interface Block {
  component?: 'question' | 'participants' | 'testQuestions'
  x: number
  y: number
  width?: number
  height?: number
  color?: string
  radius?: number
  border?: string
  label?: string
  text?: string
  size?: number
  weight?: number
  align?: 'left' | 'center' | 'right'
  icon?: string
  button?: boolean
  ink?: string
  action?: string
  field?: Field
  items?: Block[]
  row?: boolean
  dx?: number
  dy?: number
}
export interface Layout {
  width: number
  height: number
  radius: number
  color: string
  items: Block[]
}
export interface Route {
  slug: string
  title: string
  category: string
  parent?: string
  role?: '1' | '2' | '3'
  active?: string
  section?: string
}
